import math
import machine
from micropython import const


LIGHT_SEN_ADDR       = const(0x48)
DIST_SEN_ADDR        = const(0x49)
FLOOR_SEN_ADDR       = const(0x4b)

ADS7830_SINGLE       = const(0x80)
ADS7830_DIFFERENTIAL = const(0x00)
ADS7830_CHANNEL0     = const(0x00)
ADS7830_CHANNEL1     = const(0x10)
ADS7830_CHANNEL2     = const(0x20)
ADS7830_CHANNEL3     = const(0x30)
ADS7830_CHANNEL4     = const(0x40)
ADS7830_CHANNEL5     = const(0x50)
ADS7830_CHANNEL6     = const(0x60)
ADS7830_CHANNEL7     = const(0x70)
ADS7830_POWER_DOWN   = const(0x00)
ADS7830_POWER_ADIR   = const(0x0c)
ADS7830_POWER_AD_ON  = const(0x04)
ADS7830_POWER_AD_OFF = const(0x00)
ADS7830_POWER_IR_ON  = const(0x08)
ADS7830_POWER_IR_OFF = const(0x00)


class Sensors():
	_instance = None

	@micropython.native
	def __init__(self, i2c_device : machine.I2C):
		self._i2c = i2c_device
		self._fs_order  = [3, 2, 1, 0]
		# self.set_ds_angles([150, 90, 30, 330, 270, 210])
		self.set_ds_angles([150, 90, 30,60, -1, 120])
		self.set_ls_angles([90, 45, 0, 315, 270, 225, 180, 135])
	# end def

	@staticmethod
	def get_instance(i2c_device: machine.I2C = None):
		if Sensors._instance is None:
			Sensors._instance = Sensors(i2c_device)
		return Sensors._instance
	# end def
	
	@micropython.native
	def get_ds_angles(self):
		return self._ds_angles
	# end def

	@micropython.native
	def set_ds_angles(self, vlst):
		_rtrim_list(vlst)
		self._ds_angles = [-1] * len(vlst)
		for i in range(len(vlst)):
			if vlst[i] < 0: continue
			self._ds_angles[i] = _deg2rad(vlst[i])
	# end def

	@micropython.native
	def get_ls_angles(self):
		return self._ls_angles
	# end def

	@micropython.native
	def set_ls_angles(self, vlst):
		_rtrim_list(vlst)
		self._ls_angles = [-1] * len(vlst)
		for i in range(len(vlst)):
			if vlst[i] < 0: continue
			self._ls_angles[i] = _deg2rad(vlst[i])
	# end def

	@micropython.native
	def get_fs_order(self):
		return self._fs_order
	# end def

	@micropython.native
	def set_fs_order(self, vlst):
		_rtrim_list(vlst)
		self._fs_order = [-1] * len(vlst)
		for i in range(len(vlst)):
			self._fs_order[i] =vlst[i]
	# end def

	@micropython.native
	def read_light(self, av_tuples=True):
		ls_angles = self._ls_angles    # MicroPython var caching
		lsc = len(ls_angles)
		lra = self._read_adc_range(LIGHT_SEN_ADDR, 0, lsc-1)
		return [(ls_angles[i], lra[i]/255.0) for i in range(lsc)]
	# end def

	@micropython.native
	def read_light_raw(self):
		return self._read_adc_range(LIGHT_SEN_ADDR, 0, 7)
	# end def

	@micropython.native
	def read_floor(self, av_tuples=True):
		return [i/255 for i in self.read_floor_raw()]
	# end def

	@micropython.native
	def read_floor_raw(self):
		fs_order = self._fs_order    # MicroPython var caching
		nfs      = len(fs_order)     # MicroPython var caching
		data = [-1] * nfs
		i = 0
		for ch in fs_order:
			data[i] = self._read_adc_channel(FLOOR_SEN_ADDR, ch)
			i+=1
		return data
	# end def
	
	@micropython.native
	def read_distance(self, av_tuples=True):
		ds_angles = self._ds_angles    # MicroPython var caching
		dsc  = len(ds_angles)
		dsv  = None
		data = self._read_adc_range(DIST_SEN_ADDR, 0, dsc-1)
		for i in range(dsc):
			voltage = 5 * data[i] / 255
			if ( (ds_angles[i] < 0) or (voltage < 0.33) or (voltage > 2.60) ):
				dsv = -1.0
			else:
				dsv = 0.074634 * pow(voltage, -0.8972) - 0.019711
			data[i] = (ds_angles[i], dsv) if av_tuples else dsv
		return data
	# end def
	
	@micropython.native
	def read_distance_raw(self):
		return self._read_adc_range(DIST_SEN_ADDR, 0, 5)
	# end def
	
	@micropython.native
	def _read_adc_channel(self, dev_addr, channel):
		if (channel < 0) or (channel > 7): return None
		memaddr = ADS7830_SINGLE | ADS7830_POWER_AD_ON | adc_ch2C(channel)
		return int.from_bytes(
			self._i2c.readfrom_mem(dev_addr, memaddr, 1, addrsize=8)
		)
	# end def

	@micropython.native
	def _read_adc_range(self, dev_addr, first_ch, last_ch):
		if (first_ch > last_ch): return None
		data = [0] * (1+last_ch-first_ch)
		ch = first_ch
		i = 0
		while ch <= last_ch:
			memaddr = ADS7830_SINGLE | ADS7830_POWER_AD_ON | adc_ch2C(ch)
			data[i] = int.from_bytes(
				self._i2c.readfrom_mem(dev_addr, memaddr, 1, addrsize=8)
			)
			ch+= 1
			i+=1
		return data
	# end def
# end class

@micropython.native
def _deg2rad(deg):
	''' Converts to radians and returns'''
	return math.pi * deg / 180
# end def

@micropython.native
def _rtrim_list(lst):
	# [150, 90, 30,60, -1, 120, -1, -1, -1]
	'''Right-trims the list removing negative values
	   up to the first non-negative one'''
	while (len(lst) > 0) and (lst[-1] < 0):  # Trim the list
		del lst[-1]
# end def

@micropython.native
def swap(lst, i, j):
	tmp = lst[i]
	lst[i] = lst[j]
	lst[j] = tmp
# end def

@micropython.native
def adc_ch2C(ch: int):
	# From Datasheet page 14 with SD=1:
	# Ch C[2:0]    Ch C[2:0]
	#  0   000      1   100
	#  2   001      3   101
	#  4   010      5   110
	#  6   011      7   111
	#  => C = (ch%2 == 0) ? ch / 2 : ch / 2 | 0x04
	return ( ch // 2 if (ch%2 == 0) else ch // 2 | 0x04) << 4
# end def


if __name__ == '__main__':
	from machine import I2C, Pin

	i2c = I2C(1, scl=Pin(22), sda=Pin(21), freq=400000)
	sen = Sensors(i2c)
	print(i2c.scan())
	# print('light:', sen.read_light_raw())
	# print('dist:', sen.read_distance_raw())
	# print('floor:', sen.read_floor_raw())
	print('light:', sen.read_light())
	print('dist:', sen.read_distance())
	print('floor:', sen.read_floor())
