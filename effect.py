"""Approximation of the expanded stromatolites TOP network, rendered on demand."""
import json
import logging
import math
import threading
import time
from collections import OrderedDict
from pathlib import Path
import cv2
import numpy as np

LOG = logging.getLogger(__name__)

class Effect:
    def __init__(self, config_path):
        self.path = Path(config_path)
        self.lock = threading.Lock()
        self.condition = threading.Condition(self.lock)
        self.request_id = 0
        self.config_version = 0
        self.current = None
        self.preview_cache = {}
        self.high_cache = OrderedDict()
        self.failed_high = None
        self.last_request = 0.0
        self.quality = 'waiting' 
        self.result = None
        self.closed = False
        self.error = None
        self.config = self.read_config()
        self.worker = threading.Thread(target=self._work, name='effect-renderer', daemon=True)
        self.worker.start()

    def read_config(self):
        data = json.loads(self.path.read_text())
        size = int(data['render']['resolution'])
        octaves = int(data['render']['max_octaves'])
        if not 128 <= size <= 1536 or not 1 <= octaves <= 10:
            raise ValueError('resolution must be 128–1536 and max_octaves 1–10')
        if int(data['render']['encoder_max']) < int(data['render']['encoder_min']):
            raise ValueError('invalid encoder range')
        if float(data['render']['period_floor']) <= 0:
            raise ValueError('period_floor must be positive')
        if not 128 <= int(data['render'].get('preview_resolution', min(320, size))) <= min(size, 640):
            raise ValueError('preview_resolution must be between 128 and the smaller of resolution or 640')
        if not 0 <= float(data['render'].get('transition_seconds', 0.25)) <= 5:
            raise ValueError('transition_seconds must be between 0 and 5')
        if not 1 <= int(data['render'].get('steps_per_state', 10)) <= 100:
            raise ValueError('steps_per_state must be between 1 and 100')
        if not isinstance(data['render'].get('refine_full_resolution', False), bool):
            raise ValueError('refine_full_resolution must be true or false')
        if not isinstance(data['nodes'], dict) or any(not isinstance(v, dict) for v in data['nodes'].values()):
            raise ValueError('nodes must contain objects')
        palette = np.asarray(data.get('palette', [[.035,.055,.065],[.14,.23,.25],[.4,.49,.43],[.72,.72,.57],[.95,.91,.77]]), dtype=np.float32)
        if palette.shape != (5, 3) or not np.isfinite(palette).all():
            raise ValueError('palette must contain five finite RGB triples')
        reconstruction = data.get('reconstruction', {})
        low = float(reconstruction.get('contrast_low_percentile', 2))
        high = float(reconstruction.get('contrast_high_percentile', 98))
        if not 0 <= low < high <= 100:
            raise ValueError('invalid contrast percentiles')
        return data

    def reload(self):
        try:
            cfg = self.read_config()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.error = str(exc)
            LOG.warning('Effect config rejected: %s', exc)
            return False
        with self.condition:
            self.config = cfg
            self.config_version += 1
            self.preview_cache.clear()
            self.high_cache.clear()
            self.failed_high = None
            self.result = None
            self.current = None
            self.condition.notify()
        self.error = None
        return True

    def _endpoints(self, value):
        r = self.config['render']
        low, high = int(r['encoder_min']), int(r['encoder_max'])
        position = (value - low) % (high - low + 1)
        base = int(math.floor(position))
        amount = position - base
        first = low + base
        second = low + ((base + 1) % (high - low + 1))
        return (first, second, amount)

    def _compose(self, value, allow_preview=True):
        first, second, amount = self._endpoints(value)
        needed = (first,) if amount < 1e-8 else (first, second)
        for cache, quality in ((self.high_cache, 'full'), (self.preview_cache, 'preview')):
            if quality == 'preview' and not allow_preview:
                continue
            if all(key in cache for key in needed):
                self.quality = quality + ' / cached'
                if len(needed) == 1:
                    return cache[first]
                return cv2.addWeighted(cache[first], 1.0 - amount, cache[second], amount, 0)
        self.quality = 'rendering preview'
        return None

    def request(self, value):
        with self.condition:
            self.request_id += 1
            self.current = (self.request_id, value)
            self.last_request = time.monotonic()
            self.failed_high = None
            self.result = self._compose(value)
            self.condition.notify()

    def poll(self):
        with self.lock:
            result, self.result = self.result, None
        return result

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify()
        self.worker.join(timeout=2)

    def _work(self):
        while True:
            with self.condition:
                if self.closed: return
                if self.current is None:
                    self.condition.wait()
                    continue
                ident, value = self.current
                config = self.config
                version = self.config_version
                now = time.monotonic()
                first, second, amount = self._endpoints(value)
                required = (first,) if amount < 1e-8 else (first, second)
                missing_preview = [key for key in required if key not in self.preview_cache]
                missing_full = ([key for key in required if key not in self.high_cache]
                                if config['render'].get('refine_full_resolution', False) else [])
                if missing_preview:
                    task, target = 'preview', missing_preview[0]
                elif (missing_full and self.failed_high != (version, value)
                      and now - self.last_request >= .8):
                    task, target = 'full', missing_full[0]
                else:
                    r = config['render']
                    low, high = int(r['encoder_min']), int(r['encoder_max'])
                    # Bound precomputation when the encoder range is customised.
                    candidates = range(low, high + 1) if high - low <= 40 else ()
                    missing = [i for i in candidates if i not in self.preview_cache]
                    if missing:
                        task, target = 'preview', min(missing, key=lambda i: abs(i-value))
                    else:
                        delay = max(.02, .8-(now-self.last_request)) if missing_full and self.failed_high != (version, value) else None
                        self.condition.wait(timeout=delay)
                        continue
            try:
                if task == 'preview':
                    preview = dict(config)
                    preview['render'] = dict(config['render'])
                    preview['render']['resolution'] = min(int(config['render']['resolution']), int(config['render'].get('preview_resolution', min(320, int(config['render']['resolution'])))))
                    image = render(preview, target)
                else:
                    image = render(config, target)
                with self.condition:
                    if version != self.config_version: continue
                    if task == 'preview':
                        self.preview_cache[target] = image
                    else:
                        self.high_cache[target] = image
                        self.high_cache.move_to_end(target)
                        while len(self.high_cache) > 4: self.high_cache.popitem(last=False)
                    if self.current:
                        current_value = self.current[1]
                        a, b, fraction = self._endpoints(current_value)
                        needed = (a,) if fraction < 1e-8 else (a, b)
                        if target in needed:
                            composed = self._compose(current_value, allow_preview=(task == 'preview'))
                            if composed is not None:
                                self.result = composed
                    self.error = None
            except Exception as exc:
                LOG.exception('Effect render failed')
                with self.condition:
                    if version == self.config_version:
                        self.error = str(exc)
                        # Avoid a tight retry loop on invalid settings.
                        self.failed_high = (version, value)
                        if task == 'preview':
                            self.current = None


def render(config, encoder):
    r, nodes = config['render'], config['nodes']
    size = int(r['resolution']); limit = int(r['max_octaves']); floor = float(r['period_floor'])
    def params(name): return nodes.get(name, {})
    def val(p, key, default):
        try: return float(p.get(key, default))
        except (ValueError, TypeError): return default
    def noise(name, period=None):
        p = params(name)
        seed = int(r['seed']) + sum((i+1)*ord(c) for i,c in enumerate(name)) + int(val(p,'seed',0))
        rng = np.random.default_rng(seed)
        period = max(floor, abs(val(p,'period',1) if period is None else period))
        harmonics = max(1, min(limit, int(val(p,'harmon',1))))
        spread = min(8., max(1.05, val(p,'spread',2)))
        gain = min(1.5, max(0., val(p,'gain',.5)))
        field = np.zeros((size,size),dtype=np.float32); weight = 1.; total = 0.
        for octave in range(harmonics):
            # Bounded grids and octave count keep Pi compute and memory predictable.
            cells = max(2, min(size//2, int(4 / period * spread**octave)))
            grid = rng.random((cells+1,cells+1), dtype=np.float32)
            field += cv2.resize(grid,(size,size),interpolation=cv2.INTER_CUBIC)*weight
            total += weight; weight *= gain
        field = np.maximum(field / max(total, 1e-6), 0)
        exponent = max(.1, min(8., val(p,'exp',1) or 1))
        return np.clip(field**exponent * val(p,'amp',1) + val(p,'offset',0),0,1)
    def level(image, name):
        p=params(name); x=image.astype(np.float32,copy=True)
        inv=val(p,'invert',0); x=x*(1-inv)+(1-x)*inv
        x=(x-val(p,'blacklevel',0))/max(.001,1-val(p,'blacklevel',0))
        x=(x-.5)*val(p,'contrast',1)+.5
        x=np.maximum(x,0)**(1/max(.05,val(p,'gamma1',1)))
        return np.clip(x*val(p,'brightness1',1),0,1)
    def blur(image,name):
        radius = max(0,min(60,val(params(name),'size',0)))
        return cv2.GaussianBlur(image,(0,0),max(.1,radius/3)) if radius else image
    def threshold(image,name):
        p=params(name); threshold=val(p,'threshold',.5); soft=val(p,'soften',0)
        return np.clip((image-threshold)/max(soft,.001)+.5,0,1)
    def displace(image, field, amount_x, amount_y):
        yy,xx=np.indices((size,size), dtype=np.float32)
        shift=(field-.5)*size
        return cv2.remap(image,xx+shift*amount_x,yy+shift*amount_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    # Reconstruct visible branches; TD's unspecified noise defaults, blending,
    # colour lookup and displacement semantics are approximations.
    v = max(float(r['encoder_min']), min(float(r['encoder_max']), float(encoder)))
    n11 = noise('noise11',v)
    n12 = np.clip(blur(n11,'blur1') * noise('noise12'),0,1)
    n4 = noise('noise4',v/2)
    n8 = np.clip((n4+n12)*val(params('noise8'),'offset',.627),0,1)
    n2 = noise('noise2',v/100)
    d1 = displace(n2,n8,val(params('displace1'),'displaceweightx',1),val(params('displace1'),'displaceweighty',.3))
    c1 = np.minimum(n8,d1)
    n3 = noise('noise3',floor)
    c2 = np.clip(c1+level(n3,'level1'),0,1)
    l3 = level(level(c2,'level2'),'level3')
    t2 = threshold(c1,'thresh2')
    l6 = level(threshold(blur(t2,'blur3'),'thresh1'),'level6')
    n9 = noise('noise9')
    n10 = np.clip((l6+n9)*noise('noise10'),0,1)
    l7 = level(n10,'level7')
    n1 = np.clip(level(t2,'level4')*noise('noise1',v),0,1)
    n5 = noise('noise5',v)
    d2 = displace(n5,blur(n1,'blur4'),val(params('displace2'),'uvweight',.076),val(params('displace2'),'uvweight',.076))
    # lookup1 uses a 5-pixel colour-noise table. Build a stable, editable palette.
    combined = np.clip(l3*.65+d2*.35+l7,0,1)
    # A tunable contrast stretch compensates for unknown TouchDesigner defaults.
    mapping = config.get('reconstruction', {})
    low = float(mapping.get('contrast_low_percentile', 2))
    high = float(mapping.get('contrast_high_percentile', 98))
    if not 0 <= low < high <= 100:
        raise ValueError('contrast percentiles must satisfy 0 <= low < high <= 100')
    black, white = np.percentile(combined, (low, high))
    combined = np.clip((combined-black)/max(float(white-black), .001), 0, 1)
    palette = np.asarray(config.get('palette',[[.035,.055,.065],[.14,.23,.25],[.4,.49,.43],[.72,.72,.57],[.95,.91,.77]]),dtype=np.float32)
    if palette.shape != (5,3) or not np.isfinite(palette).all(): raise ValueError('palette must contain five RGB triples')
    t = np.clip(combined,0,1)*4; i=np.minimum(t.astype(np.int32),3); mix=(t-i)[...,None]
    rgb = palette[i]*(1-mix)+palette[i+1]*mix
    return np.ascontiguousarray(np.clip(rgb*255,0,255).astype(np.uint8))
