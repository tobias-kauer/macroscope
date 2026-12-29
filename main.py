import argparse, os, sys, time, logging, queue
from pathlib import Path
import pygame
from output import Output
from effect import Effect

log = logging.getLogger(__name__)

def run(simulate=False, fullscreen=True, calibrate=False, debug=False):
    events = queue.SimpleQueue()
    pygame.init()
    pygame.key.set_repeat(250, 60)
    enc = None
    effect = None
    try:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if fullscreen else pygame.display.set_mode((960, 640))
        pygame.display.set_caption('Exhibition encoder simulator' if simulate else 'Exhibition')
        pygame.mouse.set_visible(not fullscreen)
        output = Output(screen)
        if calibrate:
            output.set_calibration(True)
        canvas = output.scene
        w, h = canvas.get_size()
        big = pygame.font.Font(None, max(72, h // 3))
        small = pygame.font.Font(None, max(24, h // 28))
        local_config = Path(__file__).with_name('effect.json')
        saved_config = Path.home() / 'exhibition/effect.json'
        effect_path = Path(os.environ.get('EXHIBITION_EFFECT_CONFIG', saved_config if saved_config.exists() else local_config))
        effect = Effect(effect_path)
        if not simulate:
            from encoder import Encoder
            enc = Encoder(lambda n: events.put(('step', n)), lambda: events.put(('restart', 0)))
        value, direction = float(effect.config['render']['encoder_min']), 'Turn encoder'
        effect.request(value)
        effect_surface = None
        fade_from = None
        fade_started = 0.0
        scene_changed = True
        clock = pygame.time.Clock()
        started = time.monotonic()
        ready = False
        next_control_check = 0.0
        next_debug_update = 0.0
        calibration_request = output.path.parent / 'open-calibration'
        while True:
            if time.monotonic() >= next_control_check:
                next_control_check = time.monotonic() + 1
                try:
                    if calibration_request.exists():
                        calibration_request.unlink()
                        output.set_calibration(True)
                except OSError:
                    log.exception('Could not process calibration request')
            for event in pygame.event.get():
                if output.handle(event):
                    continue
                if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                    return 0
                if event.type == pygame.KEYDOWN and event.key == pygame.K_d:
                    debug = not debug
                    output.debug_lines = []
                    output.dirty = True
                if event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                    if effect.reload():
                        bounds = effect.config['render']
                        low, high = int(bounds['encoder_min']), int(bounds['encoder_max'])
                        value = low + ((value - low) % (high - low + 1))
                        effect.request(value)
                    output.dirty = True
                if simulate and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_UP: events.put(('step', 1))
                    elif event.key == pygame.K_DOWN: events.put(('step', -1))
                    elif event.key == pygame.K_SPACE: events.put(('restart', 0))
            encoder_changed = False
            while not events.empty():
                kind, n = events.get()
                if kind == 'restart': return 75
                settings = effect.config['render']
                low, high = int(settings['encoder_min']), int(settings['encoder_max'])
                step = 1.0 / int(settings.get('steps_per_state', 10))
                value = round(low + (value + n * step - low) % (high - low + 1), 8)
                direction = 'Clockwise' if n > 0 else 'Counterclockwise'
                encoder_changed = True
            if encoder_changed:
                effect.request(value)
            image = effect.poll()
            if image is not None:
                rows, cols = image.shape[:2]
                incoming = pygame.image.frombuffer(image.tobytes(), (cols, rows), 'RGB').convert()
                incoming = pygame.transform.smoothscale(incoming, (w, h))
                fade_from = canvas.copy() if effect_surface is not None else None
                effect_surface = incoming
                fade_started = time.monotonic()
                scene_changed = True
            duration = float(effect.config['render'].get('transition_seconds', .25))
            if fade_from is not None:
                progress = min(1.0, (time.monotonic() - fade_started) / max(.001, duration))
                if progress >= 1 or duration == 0:
                    fade_from = None
                    effect_surface.set_alpha(None)
                    canvas.blit(effect_surface, (0, 0))
                else:
                    # Smoothstep avoids abrupt starts and stops when switching states.
                    progress = progress * progress * (3 - 2 * progress)
                    canvas.blit(fade_from, (0, 0))
                    effect_surface.set_alpha(round(255 * progress))
                    canvas.blit(effect_surface, (0, 0))
                scene_changed = True
            elif scene_changed:
                if effect_surface is None:
                    canvas.fill((27, 77, 114))
                    text = small.render('Generating image...', True, 'white')
                    canvas.blit(text, text.get_rect(center=(w//2, h//2)))
                else:
                    effect_surface.set_alpha(None)
                    canvas.blit(effect_surface, (0, 0))
            if debug and time.monotonic() >= next_debug_update:
                next_debug_update = time.monotonic() + 1
                output.debug_lines = [
                    'DEBUG [D hides]   loop %.1f FPS   input: %s' % (clock.get_fps(), 'keyboard' if simulate else 'GPIO'),
                    'value: %s   last: %s   output: %sx%s   scene: %sx%s' % (value, direction, output.width, output.height, w, h),
                    'circle: %s   calibration: %s   Tab: adjust' % (output.settings['circle'], output.path),
                    'effect: %s   reload [R]   %s' % (effect.path, effect.error or effect.quality),
                ]
                output.dirty = True
            output.present(scene_changed=scene_changed)
            scene_changed = False
            if not ready and effect_surface is not None and time.monotonic() - started >= 5:
                path = os.environ.get('APP_READY_FILE')
                if path: Path(path).write_text('ready\n')
                ready = True
            clock.tick(30)
    finally:
        if enc: enc.close()
        if effect: effect.close()
        pygame.quit()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Exhibition app; arrow keys simulate the encoder in simulation mode.')
    parser.add_argument('--simulate', action='store_true', help='Use keyboard instead of GPIO')
    parser.add_argument('--fullscreen', action='store_true', help='Use fullscreen in simulation mode')
    parser.add_argument('--calibrate', action='store_true', help='Open the calibration controls at startup')
    parser.add_argument('--debug', action='store_true', help='Show input and display diagnostics')
    args = parser.parse_args()
    simulate = args.simulate or sys.platform == 'darwin'
    try:
        code = run(simulate=simulate, fullscreen=not simulate or args.fullscreen, calibrate=args.calibrate, debug=args.debug)
        if simulate and code == 75:
            os.execv(sys.executable, [sys.executable, *sys.argv])
        sys.exit(code)
    except Exception:
        log.exception('Application crashed')
        raise
