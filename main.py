import argparse, os, sys, time, logging, queue
from pathlib import Path
import pygame
from output import Output
from effect import Effect

log = logging.getLogger(__name__)

def run(simulate=False, fullscreen=True, calibrate=False, debug=False):
    events = queue.SimpleQueue()
    pygame.init()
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
        value, direction = 0, 'Turn encoder'
        effect.request(value)
        effect_surface = None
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
                        effect.request(value)
                    output.dirty = True
                if simulate and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_UP: events.put(('step', 1))
                    elif event.key == pygame.K_DOWN: events.put(('step', -1))
                    elif event.key == pygame.K_SPACE: events.put(('restart', 0))
            while not events.empty():
                kind, n = events.get()
                if kind == 'restart': return 75
                settings = effect.config['render']
                low, high = int(settings['encoder_min']), int(settings['encoder_max'])
                value = low + (value + n - low) % (high - low + 1)
                direction = 'Clockwise' if n > 0 else 'Counterclockwise'
                effect.request(value)
            image = effect.poll()
            if image is not None:
                rows, cols = image.shape[:2]
                effect_surface = pygame.image.frombuffer(image.tobytes(), (cols, rows), 'RGB').convert()
                scene_changed = True
            if scene_changed:
                if effect_surface is None:
                    canvas.fill((27, 77, 114))
                    text = small.render('Generating image...', True, 'white')
                    canvas.blit(text, text.get_rect(center=(w//2, h//2)))
                else:
                    pygame.transform.smoothscale(effect_surface, (w, h), canvas)
            if debug and time.monotonic() >= next_debug_update:
                next_debug_update = time.monotonic() + 1
                output.debug_lines = [
                    'DEBUG [D hides]   loop %.1f FPS   input: %s' % (clock.get_fps(), 'keyboard' if simulate else 'GPIO'),
                    'value: %s   last: %s   output: %sx%s   scene: %sx%s' % (value, direction, output.width, output.height, w, h),
                    'circle: %s   calibration: %s   Tab: adjust' % (output.settings['circle'], output.path),
                    'effect: %s   reload [R]   %s' % (effect.path, effect.error or 'OK'),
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
