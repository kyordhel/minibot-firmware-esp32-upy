import machine
import struct
from time import sleep_ms
from micropython import const

DRV_MOTOR_TYPE   = const(0x01)
DRV_DEADBAND     = const(0x02)
DRV_RING_LINES   = const(0x03)
DRV_MREDUCTION   = const(0x04)
DRV_WDIAMETER    = const(0x05)
DRV_SPEED        = const(0x06)
DRV_PWM          = const(0x07)
DRV_BATTERY      = const(0x08)
DRV_M1_ENC_RT    = const(0x10)
DRV_M2_ENC_RT    = const(0x11)
DRV_M3_ENC_RT    = const(0x12)
DRV_M4_ENC_RT    = const(0x13)
DRV_M1_ENC_CNT_H = const(0x20)
DRV_M1_ENC_CNT_L = const(0x21)
DRV_M2_ENC_CNT_H = const(0x22)
DRV_M2_ENC_CNT_L = const(0x23)
DRV_M3_ENC_CNT_H = const(0x24)
DRV_M3_ENC_CNT_L = const(0x25)
DRV_M4_ENC_CNT_H = const(0x26)
DRV_M4_ENC_CNT_L = const(0x27)


class Base():
	_instance = None

	@micropython.native
	def __init__(self, i2c_device: machine.I2C):
		self._addr = 0x26
		self._i2c  = i2c_device
		self._pwml = self._spdl = 0
		self._pwmr = self._spdr = 0
		self._pwmf = self._spdf = 0
		self._pwmb = self._spdb = 0

		self._sKP  = 0.0
		self._sKI  = 0.0
		self._sKD  = 0.0

		self._dKP  = 0.002
		self._dKI  = 0.000001
		self._dKD  = 0.0002
		self._abort_move = True
		self.set_pwm_caps(3000, 1800)
		self.stop()
	# end def

	@staticmethod
	def get_instance(i2c_device: machine.I2C = None):
		if Base._instance is None:
			Base._instance = Base(i2c_device)
		return Base._instance
	# end def

	@micropython.native
	def stop(self):
		self._abort_move = True
		self.set_pwm(0, 0, 0, 0)
	#end def

	@micropython.native
	def get_dist_pid_constants(self):
		return self._dKP, self._dKI, self._dKD
	#end def

	@micropython.native
	def get_pwm(self):
		return self._pwml, self._pwmr, self._pwmf, self._pwmb
	#end def

	@micropython.native
	def get_speed_pid_constants(self):
		return self._sKP, self._sKI, self._sKD
	#end def

	@micropython.native
	def get_move_time_limits(self):
		return self._minmovetime, self._maxmovetime
	#end def

	@micropython.native
	def get_speed(self):
		return self._spdl, self._spdr, self._spdf, self._spdb
	#end def

	@micropython.native
	def mv(self, distance: float, angle: float):
		a = self.rotate(angle)
		d = self.move_y(distance)
		return d, a
	#end def

	@micropython.native
	def move_x(self, distance: float):
		dKP, dKI, dKD = self._dKP, self._dKI, self._dKD # MicroPython var caching
		est_steps = distance * 9260 # 926 / 0.1; 0.1m → ~926 pulses
		self.stop()
		self._abort_move = False
		e0 = self.read_encoders_abs()
		ef = e0 + Encoders(est_steps, est_steps, 0, 0)
		err, errI = Encoders(), Encoders()

		max_time = self._estimate_move_time_ms(est_steps) + 1 #range is exclusive
		for i in range(0, max_time, 10):
			if self._abort_move: break
			ei = self.read_encoders_abs()
			err_ = err         # Backup previous error
			err  = ef - ei     # Current (ith) error = final enc value - current enc value
			errI+= err         # Update integral error
			errD = err - err_  # Calculate differential error
			pwmf = dKP * err.front + dKI * errI.front + dKD * errD.front;
			pwmb = dKP * err.back  + dKI * errI.back  + dKD * errD.back;

			if (abs(err.front + err.back) / 2) < 200: break
			self.set_pwm(0, 0, pwmf, pwmb)
			sleep_ms(10)
		# end while
		self.stop()
		self.wait_stop()
		diff = self.read_encoders_abs() - e0
		return (diff.front + diff.back) / 18520.0 # 2×9260.0
	#end def

	@micropython.native
	def move_y(self, distance: float):
		dKP, dKI, dKD = self._dKP, self._dKI, self._dKD # MicroPython var caching
		est_steps = distance * 9260 # 926 / 0.1; 0.1m → ~926 pulses
		self.stop()
		self._abort_move = False
		e0 = self.read_encoders_abs()
		ef = e0 + Encoders(0, 0, est_steps, est_steps)
		err, errI = Encoders(), Encoders()

		max_time = self._estimate_move_time_ms(est_steps) + 1 #range is exclusive
		for i in range(0, max_time, 10):
			if self._abort_move: break
			ei = self.read_encoders_abs()
			err_ = err         # Backup previous error
			err  = ef - ei     # Current (ith) error = final enc value - current enc value
			errI+= err         # Update integral error
			errD = err - err_  # Calculate differential error
			pwml = dKP * err.left  + dKI * errI.left  + dKD * errD.left;
			pwmr = dKP * err.right + dKI * errI.right + dKD * errD.right;

			if (abs(err.right + err.left) / 2) < 200: break
			self.set_pwm(pwml, pwmr, 0, 0)
			sleep_ms(10)
		# end while
		self.stop()
		self.wait_stop()
		diff = self.read_encoders_abs() - e0
		return (diff.right + diff.left) / 18520.0 # 2×9260.0
	#end def

	@micropython.native
	def rotate(self, angle: float):
		dKP, dKI, dKD = self._dKP, self._dKI, self._dKD # MicroPython var caching
		est_steps = angle * 760 # 4722 / 2π; 360° → ~4722–4816 encoder pulses
		self.stop()
		self._abort_move = False
		e0 = self.read_encoders_abs()
		ef = e0 + Encoders(-est_steps, est_steps, -est_steps, est_steps)
		err, errI = Encoders(), Encoders()

		max_time = self._estimate_move_time_ms(est_steps) + 1 #range is exclusive
		for i in range(0, max_time, 10):
			if self._abort_move: break
			ei = self.read_encoders_abs()
			err_ = err         # Backup previous error
			err  = ef - ei     # Current (ith) error = final enc value - current enc value
			errI+= err         # Update integral error
			errD = err - err_  # Calculate differential error
			pwmf = 0.6* dKP * err.front + dKI * errI.front + dKD * errD.front;
			pwmb = 0.6* dKP * err.back  + dKI * errI.back  + dKD * errD.back;
			pwml = 0.6* dKP * err.left  + dKI * errI.left  + dKD * errD.left;
			pwmr = 0.6* dKP * err.right + dKI * errI.right + dKD * errD.right;

			# print(pwmf, pwmb, pwml, pwmr)
			if (abs(err.front - err.back - err.right + err.left) / 4) < 100: break
			self.set_pwm(pwml, pwmr, pwmf, pwmb)
			sleep_ms(10)
		# end while
		self.stop()
		self.wait_stop()
		diff = self.read_encoders_abs() - e0
		return (diff.front - diff.back - diff.right + diff.left) / 3040 # 4×751.5
	#end def

	@micropython.native
	def set_dist_pid_constants(self, kp, ki, kd):
		self._dKP = kp
		self._dKI = ki
		self._dKD = kd
	#end def

	@micropython.native
	def set_move_time_limits(self, minmovetime=1000, maxmovetime=3000):
		minmovetime = int(minmovetime)
		maxmovetime = int(maxmovetime)
		if minmovetime < 0: minmovetime = 2147483647
		if maxmovetime < 0: minmovetime = 2147483647
		if maxmovetime < minmovetime: maxmovetime = minmovetime

		self._minmovetime = minmovetime
		self._maxmovetime = maxmovetime
	#end def

	@micropython.native
	def set_pwm(self, left: float, right: float, front: float = 0, back: float = 0):
		self._pwml = clamp2one(left)
		self._pwmr = clamp2one(right)
		self._pwmf = clamp2one(front)
		self._pwmb = clamp2one(back)
		l = sign(self._pwml) * int( self._pwmmin + (self._pwmmax-self._pwmmin) * abs(self._pwml) )
		r = sign(self._pwmr) * int( self._pwmmin + (self._pwmmax-self._pwmmin) * abs(self._pwmr) )
		f = sign(self._pwmf) * int( self._pwmmin + (self._pwmmax-self._pwmmin) * abs(self._pwmf) )
		b = sign(self._pwmb) * int( self._pwmmin + (self._pwmmax-self._pwmmin) * abs(self._pwmb) )
		# l = int( self._pwmmax * self._pwml )
		# r = int( self._pwmmax * self._pwmr )
		# f = int( self._pwmmax * self._pwmf )
		# b = int( self._pwmmax * self._pwmb )
		ba = struct.pack('>Bhhhh', DRV_PWM, l, f, b, r)
		return self._i2c.writeto(self._addr, ba) == 9
	#end def

	@micropython.native
	def set_pwm_caps(self, upper=3000, lower=1800):
		self._pwmmax = max(0, min(3600, upper))
		self._pwmmin = max(0, min(3600, lower))
	#end def

	@micropython.native
	def set_speed(self, left: float, right: float, front: float = 0, back: float = 0):
		l = int( 1000 * clamp2one(left) )
		r = int( 1000 * clamp2one(right) )
		f = int( 1000 * clamp2one(front) )
		b = int( 1000 * clamp2one(back) )
		ba = struct.pack('>Bhhhh', DRV_SPEED, l, f, b, r)
		return self._i2c.writeto(self._addr, ba) == 9
	#end def

	@micropython.native
	def set_speed_pid_constants(self, kp, ki, kd):
		self._sKP = kp
		self._sKI = ki
		self._sKD = kd
	#end def

	@micropython.native
	def read_batt_volt(self):
		battV = int.from_bytes(
				self._i2c.readfrom_mem(self._addr, DRV_BATTERY, 2),
				'litle', False # Little endian, unsigned
			)
		return battV / 10
	#end def

	@micropython.native
	def read_batt_perc(self):
		battV = self.read_batt_volt()
		if battV < 5.5:    return 0
		elif battV > 7.2:  return 100
		return (battV - 4.5) / 0.027
	#end def

	@micropython.native
	def read_encoders_abs(self):
		e = Encoders()
		ba = bytearray(16)
		# from DRV_M1_ENC_CNT_H (0x20) to DRV_M4_ENC_CNT_L (0x27)
		i=0
		for memaddr in range(DRV_M1_ENC_CNT_H, DRV_M4_ENC_CNT_L+1):
			shrt = self._i2c.readfrom_mem(self._addr, memaddr, 2)
			ba[i]   = shrt[0]
			ba[i+1] = shrt[1]
			i+=2
		#end for
		e.left, e.front, e.back, e.right = struct.unpack('>iiii', ba)
		return e
	#end def

	@micropython.native
	def read_encoders_dt(self):
		e = Encoders()
		e.front = int.from_bytes(self._i2c.readfrom_mem(self._addr, DRV_M2_ENC_RT, 2), 'big', True)
		e.back  = int.from_bytes(self._i2c.readfrom_mem(self._addr, DRV_M3_ENC_RT, 2), 'big', True)
		e.left  = int.from_bytes(self._i2c.readfrom_mem(self._addr, DRV_M1_ENC_RT, 2), 'big', True)
		e.right = int.from_bytes(self._i2c.readfrom_mem(self._addr, DRV_M4_ENC_RT, 2), 'big', True)
		return e
	#end def

	@micropython.native
	def wait_stop(self):
		e = self.read_encoders_dt()
		while e.average() != 0:
			sleep_ms(10)
			e = self.read_encoders_dt()
	#end def

	@micropython.native
	def _estimate_move_time_ms(self, est_steps):
		# About 4.8k encoder pulses (steps) per turn
		# Going very slow, 4s/turn, that's 1.2k steps per second
		# or 1.2 steps per millisecond.
		# For safety er add an offset of 100ms
		est = 100 + int(abs(est_steps) / 1.2)
		return min(max(est, self._minmovetime), self._maxmovetime)
	#end def
# end class



class Encoders:
	@micropython.native
	def __init__(self, front=0, back=0, left=0, right=0):
		self.front = front
		self.back  = back
		self.left  = left
		self.right = right
	# end def

	@micropython.native
	def average(self):
		return (self.front + self.back + self.left + self.right) / 4
	# end def

	@micropython.native
	def __add__(self, other):
		if isinstance(other, Encoders):
			return Encoders(
				self.front + other.front,
				self.back  + other.back,
				self.left  + other.left,
				self.right + other.right
			)
		elif isinstance(other, (int, float)):
			return Encoders(
				self.front + other,
				self.back  + other,
				self.left  + other,
				self.right + other
			)
		else: raise TypeError('Unsupported operand type')
	# end def

	@micropython.native
	def __iadd__(self, other):
		if isinstance(other, Encoders):
			self.front += other.front
			self.back  += other.back
			self.left  += other.left
			self.right += other.right
		elif isinstance(other, (int, float)):
			self.front += other
			self.back  += other
			self.left  += other
			self.right += other
		else: raise TypeError('Unsupported operand type')
		return self
	# end def

	@micropython.native
	def __sub__(self, other):
		if isinstance(other, Encoders):
			return Encoders(
				self.front - other.front,
				self.back  - other.back,
				self.left  - other.left,
				self.right - other.right
			)
		elif isinstance(other, (int, float)):
			return Encoders(
				self.front - other,
				self.back  - other,
				self.left  - other,
				self.right - other
			)
		else: raise TypeError('Unsupported operand type')
	# end def

	@micropython.native
	def __isub__(self, other: Encoders):
		if isinstance(other, Encoders):
			self.front -= other.front
			self.back  -= other.back
			self.left  -= other.left
			self.right -= other.right
		elif isinstance(other, (int, float)):
			self.front -= other
			self.back  -= other
			self.left  -= other
			self.right -= other
		else: raise TypeError('Unsupported operand type')
		return self
	# end def

	@micropython.native
	def __eq__(self, other: Encoders):
		return self.front == other.front and \
		       self.back  == other.back  and \
		       self.left  == other.left  and \
		       self.right == other.right
	# end def

	@micropython.native
	def __ne__(self, other: Encoders):
		return self.front != other.front or \
		       self.back  != other.back  or \
		       self.left  != other.left  or \
		       self.right != other.right
	# end def

	@micropython.native
	def __str__(self):
		return f'l:{self.left}, r:{self.right}, f:{self.front}, b:{self.back}'
	# end def
# end class


@micropython.native
def sign(value: float):
	if value == 0: return 0
	return 1 if value >= 0 else -1
#end def

@micropython.native
def clamp2one(value: float):
	if value < -1: return -1
	if value >  1: return  1
	return value
#end def


if __name__ == '__main__':
	from machine import I2C, Pin
	from utime import sleep

	i2c = I2C(1, scl=Pin(22), sda=Pin(21), freq=400000)
	print(i2c.scan())

	base = Base(i2c)
	print(f'Battery: {base.read_batt_volt():0.1f}V ({base.read_batt_perc():0.1f}%)')
	print(f'Encoders: {base.read_encoders_abs()}')

	# for i in range(-45, 46, 5):
	# 	print(f'rotate: {i}')
	# 	res = base.rotate(i * 3.141592 / 180)
	# 	print(f'rotated: {res}')
	# 	sleep(1)

	print('Robot will advance 0.1m')
	res = base.move_y(0.1)
	print(f'Robot moved {res:0.3f}m\n')
	sleep(2)
	print('Robot will reverse 0.1m')
	res = base.move_y(-0.1)
	print(f'Robot moved {res:0.3f}m')
	sleep(2)
	print()

	print('Robot will turn to the left')
	res = base.rotate(1.5708)
	print(f'Robot turned {(res * 57.3):0.1f}°\n')
	sleep(2)
	print('Robot will turn to the right')
	res = base.rotate(-3.1416)
	print(f'Robot turned {(res * 57.3):0.1f}°\n')
	sleep(2)
	print('Robot will turn to the left')
	res = base.rotate(1.5708)
	print(f'Robot turned {(res * 57.3):0.1f}°\n')
