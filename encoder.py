"""GPIO Zero rotary encoder adapter; imported only on Raspberry Pi."""
from gpiozero import Button, RotaryEncoder
from config import load_config

class Encoder:
    def __init__(self, on_step, on_press):
        cfg = load_config()
        self.rotary = RotaryEncoder(cfg['clk_gpio'], cfg['dt_gpio'], max_steps=0,
                                    bounce_time=cfg['debounce_seconds'])
        self.button = Button(cfg['button_gpio'], pull_up=True,
                             bounce_time=cfg['debounce_seconds'])
        self.rotary.when_rotated_clockwise = lambda: on_step(1)
        self.rotary.when_rotated_counter_clockwise = lambda: on_step(-1)
        self.button.when_pressed = on_press
    def close(self):
        self.button.close(); self.rotary.close()
