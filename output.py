"""Independent output layer: square scene -> circular mask -> four-corner warp."""
import json
import logging
import os
from pathlib import Path
import numpy as np
import pygame
import cv2

LOG = logging.getLogger(__name__)
# Avoid spawning excessive workers on small Raspberry Pi CPUs.
cv2.setNumThreads(2)

class Output:
    def __init__(self, screen):
        self.screen = screen
        self.width, self.height = screen.get_size()
        # Match the display's useful detail; allow an explicit quality/performance tradeoff.
        requested = os.environ.get('EXHIBITION_SCENE_SIZE')
        self.size = max(320, min(4096, int(requested))) if requested else max(640, min(1920, min(self.width, self.height)))
        self.scene = pygame.Surface((self.size, self.size)).convert()
        self.dirty = True
        self.path = Path(os.environ.get('EXHIBITION_OUTPUT_CONFIG', Path.home() / '.config/exhibition/output.json'))
        self.calibrating = False
        self.dragging = None
        self.fullscreen = bool(screen.get_flags() & pygame.FULLSCREEN)
        self.selected = 0
        self.message = ''
        self.debug_lines = []
        side = min(self.width, self.height) * .85
        dx, dy = side / self.width / 2, side / self.height / 2
        self.defaults = {'circle': True, 'radius': .48, 'corners': [[.5-dx,.5-dy],[.5+dx,.5-dy],[.5+dx,.5+dy],[.5-dx,.5+dy]]}
        self.settings = json.loads(json.dumps(self.defaults))
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text())
                if not self.valid(data): raise ValueError('invalid output settings')
                self.settings = data
        except (OSError, ValueError, TypeError, KeyError) as exc:
            LOG.warning('Cannot load output settings; using defaults: %s', exc)
        self.font = pygame.font.Font(None, 24)
        self._rebuild()

    @staticmethod
    def valid(data):
        try:
            c = data['corners']
            if type(data['circle']) is not bool or not .05 <= float(data['radius']) <= .5 or len(c) != 4: return False
            pts = [(float(x), float(y)) for x, y in c]
            if any(not 0 <= v <= 1 for p in pts for v in p): return False
            # Require a convex, clockwise quadrilateral with a minimum area.
            cross = []
            for i in range(4):
                a, b, d = pts[i], pts[(i+1)%4], pts[(i+2)%4]
                cross.append((b[0]-a[0])*(d[1]-b[1]) - (b[1]-a[1])*(d[0]-b[0]))
            return all(v > .0001 for v in cross)
        except (TypeError, ValueError, KeyError): return False

    def _rebuild(self):
        points = np.asarray(self.settings['corners'], dtype=np.float32) * [self.width-1, self.height-1]
        self.points = points.astype(int)
        x0 = max(0, int(np.floor(points[:, 0].min())))
        x1 = min(self.width, int(np.ceil(points[:, 0].max())) + 1)
        y0 = max(0, int(np.floor(points[:, 1].min())))
        y1 = min(self.height, int(np.ceil(points[:, 1].max())) + 1)
        self.bounds = (x0, y0, x1-x0, y1-y0)
        n = self.size - 1
        source = np.array([[0,0],[n,0],[n,n],[0,n]], dtype=np.float32)
        destination = (points - [x0, y0]).astype(np.float32)
        self.transform = cv2.getPerspectiveTransform(source, destination)
        self.mask = None
        if self.settings['circle']:
            self.mask = np.zeros((self.size, self.size), dtype=np.uint8)
            cv2.circle(self.mask, (self.size // 2, self.size // 2),
                       int(self.settings['radius'] * self.size), 255, -1, cv2.LINE_AA)
        self.dirty = True

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.settings, indent=2) + '\n')
            os.replace(tmp, self.path)
            self.message = 'Saved calibration'
        except OSError as exc:
            LOG.exception('Could not save output settings')
            self.message = 'Save failed: ' + str(exc)

    def handle(self, event):
        """Consume calibration input before the application sees it."""
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_F1, pygame.K_TAB):
            self.set_calibration(not self.calibrating)
            self.dirty = True
            return True
        if not self.calibrating: return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            x, y = event.pos
            distances = [(int(p[0])-x)**2 + (int(p[1])-y)**2 for p in self.points]
            nearest = min(range(4), key=distances.__getitem__)
            if distances[nearest] <= 45**2:
                self.selected = self.dragging = nearest
            self.dirty = True
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = None
            return True
        if event.type == pygame.MOUSEMOTION and self.dragging is not None:
            candidate = json.loads(json.dumps(self.settings))
            candidate['corners'][self.dragging] = [max(0, min(1, event.pos[0] / max(1, self.width-1))), max(0, min(1, event.pos[1] / max(1, self.height-1)))]
            if self.valid(candidate):
                self.settings = candidate
                self._rebuild()
            return True
        if event.type != pygame.KEYDOWN: return False
        self.dirty = True
        if event.key == pygame.K_ESCAPE:
            self.set_calibration(False)
        elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
            self.selected = event.key - pygame.K_1
        elif event.key in (pygame.K_F2, pygame.K_RETURN, pygame.K_KP_ENTER): self.save()
        elif event.key == pygame.K_F3:
            self.settings = json.loads(json.dumps(self.defaults)); self._rebuild(); self.message = 'Defaults restored; F2 saves'
        elif event.key == pygame.K_c:
            self.settings['circle'] = not self.settings['circle']; self._rebuild()
        elif event.key in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
            delta = .01 if event.key == pygame.K_RIGHTBRACKET else -.01
            self.settings['radius'] = max(.05, min(.5, self.settings['radius'] + delta)); self._rebuild()
        elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
            step = 10 if event.mod & pygame.KMOD_SHIFT else 1
            dx = (int(event.key == pygame.K_RIGHT) - int(event.key == pygame.K_LEFT)) * step / max(1, self.width-1)
            dy = (int(event.key == pygame.K_DOWN) - int(event.key == pygame.K_UP)) * step / max(1, self.height-1)
            candidate = json.loads(json.dumps(self.settings))
            candidate['corners'][self.selected][0] += dx
            candidate['corners'][self.selected][1] += dy
            if self.valid(candidate):
                self.settings = candidate; self._rebuild()
        return True

    def set_calibration(self, enabled):
        self.calibrating = enabled
        self.dragging = None
        pygame.mouse.set_visible(enabled or not self.fullscreen)
        pygame.key.set_repeat(250, 30) if enabled else pygame.key.set_repeat()
        self.dirty = True

    def present(self, scene_changed=True):
        # Static scenes can skip the warp and display update until something changes.
        if not (scene_changed or self.dirty):
            return
        scene = self.scene
        if self.calibrating:
            scene = self.scene.copy()
            n = self.size
            pygame.draw.circle(scene, (100,200,255), (n//2,n//2), int(self.settings['radius']*n)-2, max(1,n//320))
            pygame.draw.line(scene, (100,200,255), (0,n//2), (n-1,n//2), 1)
            pygame.draw.line(scene, (100,200,255), (n//2,0), (n//2,n-1), 1)
        # Pygame uses width-first arrays; OpenCV uses height-first RGB arrays.
        source = np.ascontiguousarray(pygame.surfarray.array3d(scene).transpose(1, 0, 2))
        if self.mask is not None:
            source = cv2.bitwise_and(source, source, mask=self.mask)
        x, y, w, h = self.bounds
        warped = cv2.warpPerspective(source, self.transform, (w, h), flags=cv2.INTER_LINEAR,
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=(0,0,0))
        self.screen.fill('black')
        self.screen.blit(pygame.image.frombuffer(warped, (w, h), 'RGB'), (x, y))
        if self.calibrating:
            pygame.draw.lines(self.screen, (255,180,30), True, self.points.tolist(), 2)
            for i, p in enumerate(self.points):
                point = (int(p[0]), int(p[1]))
                pygame.draw.circle(self.screen, (255,255,255) if i == self.selected else (255,180,30), point, 7)
                self.screen.blit(self.font.render(str(i+1), True, (255,255,255)), (point[0]+8, point[1]+8))
            lines = ['CALIBRATION  Tab/Esc: exit   drag corners or 1-4 + arrows   Shift: fast',
                     'C: circle on/off   [ ]: radius   Enter: save   F3: defaults', self.message]
            for i, line in enumerate(lines):
                if line:
                    text = self.font.render(line, True, 'white', 'black')
                    self.screen.blit(text, (8, 8 + i*23))
        elif self.debug_lines:
            for i, line in enumerate(self.debug_lines):
                text = self.font.render(line, True, 'white', 'black')
                self.screen.blit(text, (8, 8 + i*23))
        pygame.display.flip()
        self.dirty = False
