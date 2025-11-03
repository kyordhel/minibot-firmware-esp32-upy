from machine import Pin
from utime import sleep
from _thread import start_new_thread
import gc
import json
import math
import network

import minibot
import settings
import behaviors
import tcpserver
from tcpserver.constants import *
import web

nic = None
curr_bhv = 0
ledb = Pin(4, Pin.OUT)
ledr = Pin(25, Pin.OUT)
ledg = Pin(26, Pin.OUT)
ledb.on()
ledg.on()
ledr.on()

def main():
	# First setup the minibot
	minibot.init(sda=Pin(21), scl=Pin(22))
	mb = minibot.Base.get_instance()
	print('Minibot v0.1')
	print(f'Battery: {mb.read_batt_volt()}V ({int(mb.read_batt_perc())}%)')
	print(b'Initialized')

	ledr.off()
	# Read the settings
	settings.load(b'settings.conf')
	print(b'Settings loaded')

	ledr.on()
	# Setup wireless connection
	setup_wifi()
	print(b'Wifi setup complete')
	ledg.off()

	# Cleanup
	# gc.collect()

	# Setup TCP server
	tcpserver.start(nic, 9000, handle_tcp_request)
	print(b'Tcp server started')
	ledg.on()

	start_new_thread(behaviors_task, [])

	# Start web server
	ledb.off()
	# web.start(nic, handle_web_command)
	web.start(nic, handle_web_command, run_async=False)
	print(b'Web server started')
	ledb.on()

	# Main loop
	while True:
		sleep(1)
# end def



def behaviors_task():
	global curr_bhv
	loopcnt = 60
	curr_bhv = 0
	while True:
		if loopcnt >= 60:
			loopcnt = 0
			print(f'Free memory: {gc.mem_free()//1024}kb')
		#end if
		behf = {
			1 : behaviors.behavior1_step,
			# 2 : behaviors.behavior2_step,
			# 3 : behaviors.behavior3_step,
			# 4 : behaviors.behavior4_step,
			# 5 : behaviors.behavior5_step,
		}.get(curr_bhv, None)
		if callable(behf): behf()
		else: sleep(1)
# end def

def setup_wifi():
	st = settings.settings
	if st['WIFI_MODE'] == 'ap':
		setup_wifi_ap()
	else:
		setup_wifi_client()
	network.hostname(st['WIFI_HOST'])
	setup_wifi_ip()
# end def

def handle_tcp_request(request):
	cmd, args = request.cmd, request.args # MicroPython var caching
	mb = minibot.Base.get_instance()
	ms = minibot.Sensors.get_instance()

	if cmd == tcpserver.CmdStop:
		mb.stop()
		return tcpserver.Reply(request, True)

	if cmd == tcpserver.CmdMV:
		M_PI_2 = minibot.M_PI_2
		d, t = mb.mv(*args)
		res = ( d*math.cos(t+M_PI_2), d*math.sin(t+M_PI_2), t )
		return tcpserver.Reply(request, True, res)

	elif cmd == tcpserver.CmdGetPWM:
		res = mb.get_pwm()
		return tcpserver.Reply(request, True, res)

	elif cmd == tcpserver.CmdGetSpeed:
		res = mb.get_speed()
		return tcpserver.Reply(request, True, res)

	elif cmd in (tcpserver.CmdSetPWM2, tcpserver.CmdSetPWM4):
		mb.set_pwm(*args)
		return tcpserver.Reply(request, True)

	elif cmd in (tcpserver.CmdSetSpeed2, tcpserver.CmdSetSpeed4):
		mb.set_speed(*args)
		return tcpserver.Reply(request, True)

	elif cmd == tcpserver.CmdReadAll:
		batt  = (mb.read_batt_volt(), int(mb.read_batt_perc()))
		dist  = ms.read_distance()
		floor = ms.read_floor()
		light = ms.read_light()
		return tcpserver.ReadAllReply(request, batt, dist, floor, light, True)

	elif cmd == tcpserver.CmdReadBatt:
		res = (mb.read_batt_volt(), int(mb.read_batt_perc()))
		return tcpserver.Reply(request, True, res)

	elif cmd == tcpserver.CmdReadDist:
		res = ms.read_distance()
		return tcpserver.ReadDistanceReply(request, True, res)

	elif cmd == tcpserver.CmdReadFloor:
		res = ms.read_floor()
		return tcpserver.Reply(request, True, res)

	elif cmd == tcpserver.CmdReadLight:
		res = ms.read_light()
		return tcpserver.ReadLightReply(request, True, res)
	return None
# end def

def handle_web_command(cmd, args):
	mb = minibot.Base.get_instance()
	ms = minibot.Sensors.get_instance()
	if (args is not None) and (len(args) > 1):
		req = '{} {}'.format( cmd, ' '.join([str(a) for a in args]) )
	else:
		req = cmd
	res = None
	try:
		fargs = [float(a) for a in args] if (args is not None) and (len(args) > 1) else []
	except Exception as e:
		fargs = []
	try:
		if cmd == b'stop':
			mb.stop()
			res = b'OK'
		elif cmd == b'mv' and len(fargs) == 2:
			res = mb.mv(*fargs)
		elif cmd == b'speed' and (len(fargs) == 2 or len(fargs) == 4):
			mb.set_speed(*fargs)
			res = mb.get_speed()
		elif cmd == b'pwm' and (len(fargs) == 2 or len(fargs) == 4):
			mb.set_pwm(*fargs)
			res = mb.get_pwm()
		elif cmd == b'behavior':
			global curr_bhv
			if (args is not None) and args[0].isdigit():
				curr_bhv = int(args[0])
			res = curr_bhv
		elif cmd == b'sensors':
			res = {
				'light'    : ms.read_light(),
				'distance' : ms.read_distance(),
				'battery'  : mb.read_batt_perc(),
			}
	except Exception as e:
		import sys
		sys.print_exception(e)
		res = None
	return json.dumps({'req':req, 'res':res})
# end def

def setup_wifi_ap():
	global nic
	st = settings.settings
	nic = network.WLAN(network.AP_IF)
	nic.active(False)
	nic.config(ssid=st['WIFI_SSID'])
	if st['WIFI_AUTH'] != 'open':
		nic.config(key=st['WIFI_PASS'])
	auth = {
		'open'      : network.AUTH_OPEN,
		'wep'       : network.AUTH_WEP,
		'wpa'       : network.AUTH_WPA_PSK,
		'wpa2'      : network.AUTH_WPA2_PSK,
		'wpa3'      : network.AUTH_WPA3_PSK,
		'wpa/wpa2'  : network.AUTH_WPA_WPA2_PSK,
		'wpa2/wpa3' : network.AUTH_WPA2_WPA3_PSK,
	}.get(st['WIFI_AUTH'], network.AUTH_WPA_WPA2_PSK)
	nic.config(security=auth)
	nic.active(True)
	nic.config(pm=nic.PM_NONE)
	nic.config(txpower=20)
	print('Initializing AP with SSID', st['WIFI_SSID'], end='')
	while not nic.active():
		print(end='.')
		sleep(1)
	print('\nInitialized!')
# end def

def setup_wifi_client():
	global nic
	st = settings.settings
	nic = network.WLAN(network.STA_IF)
	nic.active(False)
	nic.active(True)
	nic.config(pm=nic.PM_NONE)
	nic.config(txpower=10)
	nic.connect(st['WIFI_SSID'], st['WIFI_PASS'])
	print('Connecting to ', st['WIFI_SSID'], end='')
	while not nic.isconnected():
		print(end='.')
		sleep(1)
	print('\nConnected!')
# end def

def setup_wifi_ip():
	st = settings.settings
	ip = st['WIFI_ADDR']
	if len(ip) < 7: return
	slashpos = ip.find('/')
	if slashpos != -1:
		zeroes = 32 - int(ip[slashpos+1:])
		ip     = ip[:slashpos]
		imask  = (4294967295 >> zeroes) << zeroes
		mask   = f'{(imask>>24)&0xff}.{(imask>>16)&0xff}.{(imask>>8)&0xff}.{(imask)&0xff}'
	else: mask = '255.255.255.0'
	nic.ifconfig((st['WIFI_ADDR'], mask, st['WIFI_GATE'], st['WIFI_DNS']))
# end def

if __name__ == '__main__':
	main()
