import os
import re
from minibot import Base, Sensors

_rx_kv_pair= re.compile(r'^([A-Z_]+)=([^\s#]+|(\'[^\']*\')|("[^"]*"))?')

default = {
	# Wireless
	'WIFI_MODE'   : 'ap',
	'WIFI_SSID'   : 'Minibot',
	'WIFI_PASS'   : '12345678',
	'WIFI_AUTH'   : 'wpa2',
	'WIFI_HOST'   : 'minibot.local',
	'WIFI_ADDR'   : '192.168.1.1/24',
	'WIFI_GATE'   : '192.168.1.1',
	'WIFI_DNS'    : '192.168.1.1',

	# Sensors
	'SEN_LIGHT'   : [90,45,0,315,270,225,180,135],
	'SEN_DIST'    : [150,90,30,330,270,210],
	'SEN_FLOOR'   : [3,2,1,0,-1,-1,-1,-1],

	# Base control
	'PWM_MIN'     : 1800,
	'PWM_MAX'     : 3000,
	'PCTRL_KP'    : 0.002,
	'PCTRL_KI'    : 0.000001,
	'PCTRL_KD'    : 0.0002,
	'SCTRL_KP'    : 0.0,
	'SCTRL_KI'    : 0.0,
	'SCTRL_KD'    : 0.0,

	'MOVE_MS_MIN' : 1000,
	'MOVE_MS_MAX' : 3000,
}


def load(settings_file):
	global settings
	base     = Base.get_instance()
	sensors  = Sensors.get_instance()
	settings = from_file(settings_file)
	base.set_dist_pid_constants(
		settings['PCTRL_KP'], settings['PCTRL_KI'], settings['PCTRL_KD'])
	base.set_speed_pid_constants(
		settings['SCTRL_KP'], settings['SCTRL_KI'], settings['SCTRL_KD'])
	base.set_pwm_caps(settings['PWM_MAX'], settings['PWM_MIN'])
	base.set_move_time_limits(settings['MOVE_MS_MIN'], settings['MOVE_MS_MAX'])
	sensors.set_ds_angles(settings['SEN_DIST' ])
	sensors.set_ls_angles(settings['SEN_LIGHT'])
	sensors.set_fs_order( settings['SEN_FLOOR'])
# end def


def from_file(fname):
	settings = {}
	with open(fname, 'r') as f:
		line = f.readline()
		while line:
			cmntpos = line.find('#')
			if cmntpos != -1:
				line = line[:cmntpos]
			line = line.strip()
			if len(line) < 2:
				line = f.readline()
				continue
			m = _rx_kv_pair.match(line)
			if not m:
				line = f.readline()
				continue
			k, v = m.group(1), m.group(2)
			settings[k] = _xtract(v)
			line = f.readline()
	validate(settings)
	return settings
# end def


def validate(settings):
	validate_wifi(settings)
	validate_sens(settings)
	validate_ctrl(settings)
	validate_rest(settings)
# end def


def validate_wifi(st):
	if not st_any_of(st, 'WIFI_MODE', ['ap', 'client']):
		st['WIFI_MODE'] = default['WIFI_MODE']
	if not st_any_of(st, 'WIFI_AUTH',
		('open', 'wep', 'wpa', 'wpa2', 'wpa3', 'wpa/wpa2', 'wpa2/wpa3')):
		st['WIFI_AUTH'] = default['WIFI_AUTH']
	if st_is_empty(st, 'WIFI_SSID', 3):
		st['WIFI_SSID'] = default['WIFI_SSID']
	if st_is_empty(st, 'WIFI_PASS', 8):
		if st['WIFI_MODE'] == 'ap':
			st['WIFI_AUTH'] = 'open'
		else: st['WIFI_PASS'] = ''
	if st_is_empty(st, 'WIFI_HOST', 2):
		st['WIFI_HOST'] = default['WIFI_HOST']
	if not st_is_ip(st, 'WIFI_ADDR'):
		st['WIFI_ADDR'] = default['WIFI_ADDR'] if st['WIFI_MODE'] == 'ap' else ''
	if not st_is_ip(st, 'WIFI_GATE'):
		st['WIFI_GATE'] = default['WIFI_ADDR'] if st['WIFI_MODE'] == 'ap' else ''
	if not st_is_ip(st, 'WIFI_DNS' ):
		st['WIFI_DNS']  = default['WIFI_ADDR'] if st['WIFI_MODE'] == 'ap' else ''
# end def


def validate_sens(st):
	st['SEN_LIGHT'] = st_to_fltlst(st, 'SEN_LIGHT', default['SEN_LIGHT'], -1, 360)
	st['SEN_DIST' ] = st_to_fltlst(st, 'SEN_DIST',  default['SEN_DIST' ], -1, 360)
	st['SEN_FLOOR'] = st_to_intlst(st, 'SEN_FLOOR', default['SEN_FLOOR'], -1, 8)
# end def

def validate_ctrl(st):
	st['PWM_MIN']  = st_to_int(  st, 'PWM_MIN',  default['PWM_MIN'],  0, 3600)
	st['PWM_MAX']  = st_to_int(  st, 'PWM_MAX',  default['PWM_MAX'],  0, 3600)
	st['PCTRL_KP'] = st_to_float(st, 'PCTRL_KP', default['PCTRL_KP'], 0, 1e6)
	st['PCTRL_KI'] = st_to_float(st, 'PCTRL_KI', default['PCTRL_KI'], 0, 1e6)
	st['PCTRL_KD'] = st_to_float(st, 'PCTRL_KD', default['PCTRL_KD'], 0, 1e6)
	st['SCTRL_KP'] = st_to_float(st, 'SCTRL_KP', default['SCTRL_KP'], 0, 1e6)
	st['SCTRL_KI'] = st_to_float(st, 'SCTRL_KI', default['SCTRL_KI'], 0, 1e6)
	st['SCTRL_KD'] = st_to_float(st, 'SCTRL_KD', default['SCTRL_KD'], 0, 1e6)
# end def


def validate_rest(st):
	st['MOVE_MS_MIN']  = st_to_int(  st, 'MOVE_MS_MIN',  default['MOVE_MS_MIN'],  -1, 2147483647)
	st['MOVE_MS_MAX']  = st_to_int(  st, 'MOVE_MS_MAX',  default['MOVE_MS_MAX'],  -1, 2147483647)
# end def



def st_any_of(st, key, values):
	return (key in st) and (st[key] in values)
# end def


def st_is_empty(st, key, minlength=1):
	return (key not in st) or ( len(st[key]) < minlength )
# end def


def st_to_int(st, key, default, min=-2147483648, max=2147483647):
	if (not key in st) or (st[key] in ('', None)): return default
	val = st[key]
	try:
		val = int(val)
		return default if (val < min) or (val > max) else val
	except ValueError as verr:
		return default
# end def


def st_to_float(st, key, default, min=-3.4e38, max=3.4e38):
	if (not key in st) or (st[key] in ('', None)): return default
	val = st[key]
	try:
		val = float(val)
	except ValueError as verr:
		return default
	return default if (val < min) or (val > max) else val
# end def


def st_to_intlst(st, key, default, min=-2147483648, max=2147483647):
	if (not key in st) or (st[key] in ('', None)): return default
	val = st[key].split(',')
	for i in range(len(val)):
		try:
			val[i] = int(val[i].strip())
			if val[i] == -1: continue
			val[i] = default[i] if (val[i] < min) or (val[i] >= max) else val[i]
		except ValueError as verr:
			return default
	return val
# end def


def st_to_fltlst(st, key, default, min=-3.4e38, max=3.4e38):
	if (not key in st) or (st[key] in ('', None)): return default
	val = st[key].split(',')
	for i in range(len(val)):
		try:
			val[i] = float(val[i].strip())
			if val[i] == -1: continue
			val[i] = default[i] if (val[i] < min) or (val[i] >= max) else val[i]
		except ValueError as verr:
			return default
	return val
# end def


def _xtract(v):
	if   ( v    is None  ) or  ( len(v) < 1    ) : return ''
	elif ( v[0] in '"\'' ) and ( v[0] == v[-1] ) : v = v[1:-1]
	return v.strip()
# end def


def st_is_ip(st, key):
	if (key not in st) or not isinstance(st[key], str): return False
	parts = st[key].split('.')
	if len(parts) != 4: return False
	if '/' in parts[3]: parts[3] = parts[3][:parts[3].index('/')]
	return parts[0].isdigit() and ( int(parts[0]) < 255 ) and \
	       parts[1].isdigit() and ( int(parts[1]) < 255 ) and \
	       parts[2].isdigit() and ( int(parts[2]) < 255 ) and \
	       parts[3].isdigit() and ( int(parts[3]) < 255 )
# end def


