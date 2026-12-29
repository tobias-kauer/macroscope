import argparse, os, sys, time, logging, queue
from pathlib import Path
import pygame
from output import Output

log = logging.getLogger(__name__)

def run(simulate=False, fullscreen=True):
    events = queue.SimpleQueue()
    pygame.init()
    enc = None
    try:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if fullscreen else pygame.display.set_mode((960, 640))
        pygame.display.set_caption('Exhibition encoder simulator' if simulate else 'Exhibition')
        pygame.mouse.set_visible(not fullscreen)
        output = Output(screen)
        canvas = output.scene
        w, h = canvas.get_size()
        big = pygame.font.Font(None, max(72, h // 3))
        small = pygame.font.Font(None, max(24, h // 28))
        background = pygame.Surface((w, h)).convert()
        background.fill((27, 77, 114))
        for pos in range(0, w, max(1, w // 12)):
            pygame.draw.line(background, (42, 102, 138), (pos, 0), (pos, h), max(1, w // 800))
            pygame.draw.line(background, (42, 102, 138), (0, pos), (w, pos), max(1, w // 800))
        pygame.draw.circle(background, (106, 164, 188), (w//2, h//2), int(w*.40), max(1, w//500))
        if not simulate:
            from encoder import Encoder
            enc = Encoder(lambda n: events.put(('step', n)), lambda: events.put(('restart', 0)))
        value, direction = 0, 'Turn encoder'
        scene_changed = True
        clock = pygame.time.Clock()
        started = time.monotonic()
        ready = False
        while True:
            for event in pygame.event.get():
                if output.handle(event):
                    continue
                if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                    return 0
                if simulate and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_UP: events.put(('step', 1))
                    elif event.key == pygame.K_DOWN: events.put(('step', -1))
                    elif event.key == pygame.K_SPACE: events.put(('restart', 0))
            while not events.empty():
                kind, n = events.get()
                if kind == 'restart': return 75
                value += n
                direction = 'Clockwise' if n > 0 else 'Counterclockwise'
                scene_changed = True
            if scene_changed:
                canvas.blit(background, (0, 0))
                text = big.render(str(value), True, 'white')
                canvas.blit(text, text.get_rect(center=(w // 2, h // 2)))
                label = small.render(direction, True, 'white')
                canvas.blit(label, label.get_rect(center=(w // 2, int(h * .70))))
                label = small.render(os.getenv('APP_VERSION', 'local') + ' | ' + os.getenv('APP_UPDATE_STATUS', 'local'), True, 'white')
                canvas.blit(label, label.get_rect(center=(w // 2, int(h * .19))))
            output.present(scene_changed=scene_changed)
            scene_changed = False
            if not ready and time.monotonic() - started >= 5:
                path = os.environ.get('APP_READY_FILE')
                if path: Path(path).write_text('ready\n')
                ready = True
            clock.tick(30)
    finally:
        if enc: enc.close()
        pygame.quit()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Exhibition app; arrow keys simulate the encoder in simulation mode.')
    parser.add_argument('--simulate', action='store_true', help='Use keyboard instead of GPIO')
    parser.add_argument('--fullscreen', action='store_true', help='Use fullscreen in simulation mode')
    args = parser.parse_args()
    simulate = args.simulate or sys.platform == 'darwin'
    try:
        code = run(simulate=simulate, fullscreen=not simulate or args.fullscreen)
        if simulate and code == 75:
            os.execv(sys.executable, [sys.executable, *sys.argv])
        sys.exit(code)
    except Exception:
        log.exception('Application crashed')
        raise
