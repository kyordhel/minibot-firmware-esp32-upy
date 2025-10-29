import math
from micropython import const
from minibot.sensors import Sensors

M_PI     = const(math.pi)
M_TWO_PI = const(2 * math.pi)
M_PI_2   = const(math.pi / 2)
M_PI_4   = const(math.pi / 4)

QUADRANTS = (
		'right',
		'front-right',
		'front',
		'front-left',
		'left',
		'back-left',
		'back',
		'back-right',
)

@micropython.native
def get_light_source():
	# Sensor order (y = front):
	#	   90° 45° 0° 315° 270° 225° 180° 135°
	data = Sensors.get_instance().read_light()
	if not data: return 0, 0

	x, y, phi = 0, 0, M_PI_2
	for d in data:
		x+= d[1] * math.cos(d[0]);
		y+= d[1] * math.sin(d[0]);
		phi-= M_PI_4;
	ls_angle    = math.atan2(y, x);
	ls_strength = math.sqrt(x*x + y*y);
	return ls_angle, ls_strength
#end def

@micropython.native
def get_light_quadrant_name(ls_angle):
	# Front at 90° (y axis) range from 112.5–67.5
	ls_angle+= 0.3927
	while ls_angle <  0:        ls_angle+= M_TWO_PI;
	while ls_angle >= M_TWO_PI: ls_angle-= M_TWO_PI;
	qi = int(8 * ls_angle / M_TWO_PI);
	return QUADRANTS[qi];
#end def
