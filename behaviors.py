import math
from utime import sleep, sleep_ms
from micropython import const

from minibot import Base, Sensors
from minibot import get_light_source, get_light_quadrant_name

ADVANCE = 0.1 # How much the robot advances every step
OBS_DST = 0.1 # Distance to obstacle to trigger avoidance

OBS_NONE  = const(0x00)
OBS_LEFT  = const(0x02)
OBS_RIGHT = const(0x01)
OBS_FRONT = const(0x03)
OBS_NAMES = ( 'none', 'left', 'right', 'front' )


M_PI     = const(math.pi)
M_TWO_PI = const(2 * math.pi)
M_PI_2   = const(math.pi / 2)
M_PI_4   = const(math.pi / 4)




def behavior0_step():
	Base.get_instance().stop()
	sleep(1);
#end def


def behavior1_step():
	ls_angle, ls_strength = get_light_source()
	if ls_strength < 0.05: # Arrived to light source
		print('Arrived to light source (r={:0.3f}, θ={:0.1f})'.format( ls_strength, ls_angle*57.3 ));
		sleep(1);
		return
	# end if
	print('Light source detected: {} (θ={:0.1f})'.format( get_light_quadrant_name(ls_angle), ls_angle*57.3 ));
	obs = detect_obstacles();
	print(f'  Obstacles? {get_obstacle_name(obs)}')
	if obs:  avoid_obstacle(obs)
	else:    move_towards_light(ls_angle)
#end def


def get_obstacle_name(obs):
	return OBS_NAMES[obs]
#end def


def detect_obstacles():
	ms = Sensors.get_instance()
	# Sensor order (y = front):
	#	150° 90° 30° 330° 270° 210°
	#
	# Only frontal sensors are considered (150L, 90F, 30R)
	data = ms.read_distance(False)
	obsl = ( data[0] > 0 ) and ( (data[0] * 0.5) <= OBS_DST )
	obsf = ( data[1] > 0 ) and ( (data[1] * 1.0) <= OBS_DST )
	obsr = ( data[2] > 0 ) and ( (data[2] * 0.5) <= OBS_DST )
	if obsf or (obsl and obsr): return OBS_FRONT
	elif obsl : return OBS_LEFT
	elif obsr : return OBS_RIGHT
	return OBS_NONE
#end def


def avoid_obstacle(obs):
	mb = Base.get_instance()
	if   obs == OBS_LEFT:
		mb.mv(ADVANCE, -M_PI_4)
	elif obs == OBS_RIGHT:
		mb.mv(ADVANCE,  M_PI_4)
	elif obs == OBS_FRONT:
		mb.mv(ADVANCE,  M_PI_2)
		mb.mv(      0, -M_PI_2)
#end def


def move_towards_light(ls_angle):
	mb = Base.get_instance()
	#/ Robot advances over y axis (90° means no rotation).
	#/ Thus angle must be shifted -90°
	#/ 1. Substract π/2 from angle
	ra = ls_angle - M_PI_2
	# 2. Whatever the angle is, normalize it to [0, 2π)
	while ra < 0:         ra+= M_TWO_PI
	while ra >= M_TWO_PI: ra-= M_TWO_PI
	# 3. Shift back to [-π, π] for the shortest turn
	if ra > M_PI: ra-= M_TWO_PI
	mb.mv(0.1, ra)
#end def
