from gpiozero import Button, RotaryEncoder
from config import load_config
import time
c=load_config(); r=RotaryEncoder(c['clk_gpio'],c['dt_gpio'],bounce_time=c['debounce_seconds'])
b=Button(c['button_gpio'],pull_up=True,bounce_time=c['debounce_seconds'])
r.when_rotated_clockwise=lambda: print('clockwise')
r.when_rotated_counter_clockwise=lambda: print('counterclockwise')
b.when_pressed=lambda: print('button pressed')
print('Turn encoder or press button; Ctrl-C exits')
try: time.sleep(10**9)
except KeyboardInterrupt: pass
finally: b.close(); r.close()
