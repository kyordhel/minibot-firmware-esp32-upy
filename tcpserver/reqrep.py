import ustruct
from micropython import const
from tcpserver.constants import *

class Request:
	# @micropython.native
	def __init__(self, src, reqId, cmd, args=None):
		self.src  = src
		self.id   = reqId
		self.cmd  = cmd
		self.args = args
	# end def

	def __str__(self):
		'''For debug purposes only'''
		cmd = {
			0x0000 : 'Stop',
			0x0100 : 'MV',
			0x1000 : 'GetPWM',
			0x1200 : 'SetPWM2',
			0x1400 : 'SetPWM4',
			0x2000 : 'GetSpeed',
			0x2200 : 'SetSpeed2',
			0x2400 : 'SetSpeed4',
			0x4000 : 'ReadAll',
			0x4100 : 'ReadBatt',
			0x4200 : 'ReadDist',
			0x4300 : 'ReadFloor',
			0x4400 : 'ReadLight',
		}.get(self.cmd, f'0x{self.cmd:08x}')
		args = ''
		if self.args is not None:
			args = f' {self.args}'
		return f'<Req{self.id}|{cmd}{args}>'
	# end def
# end class

class Reply:
	# @micropython.native
	def __init__(self, request, success=False, results=None):
		self.request = request
		self.success = success
		self.results = results
	# end def

	# @micropython.native
	def write_payload(self, buffer, offset=0):
		req, res = self.request, self.results # MicroPython var caching
		cmd = req.cmd      # MicroPython var caching
		# Write a response size (update later if needed)
		ustruct.pack_into('<IIIB', buffer, offset,
			13, req.id, cmd, self.success)
		fmt, size = None, 13
		# Pick format
		if cmd in (CmdStop, CmdSetPWM2, CmdSetSpeed2, CmdSetPWM4, CmdSetSpeed4):
			return 13
		if res is None or len(res) < 2:
			#Missing required results. Update success and leave
			ustruct.pack_into('<B', buffer, 12, False)
			return 13

		if cmd == CmdMV:
			fmt = '<ff'
			size+= 8
		elif cmd in (CmdGetPWM, CmdGetSpeed):
			fmt = '<ffff'
			size+= 16
		elif cmd == CmdReadBatt:
			fmt = '<fb'
			size+= 5
		elif cmd == CmdReadDist:
			fmt = '<H' + 'f' * len(res)
			size+= 2 + len(res) * 4
		elif cmd == CmdReadFloor:
			fmt = '<ffff'
			size+= 16
		elif cmd == CmdReadLight:
			fmt = '<ffffffffffffffff'
			size+= 64
		if (fmt is None) or (res is None) or ((len(fmt)-1) != len(res)):
			ustruct.pack_into('<B', buffer, offset+12, False)
			return 13
		# Write results
		ustruct.pack_into(fmt, buffer, offset+13, *res)
		# Update size
		ustruct.pack_into('<I', buffer, offset, size)
		return size
	#end def

	def __str__(self):
		'''For debug purposes only'''
		cmd = {
			0x0000 : 'Stop',
			0x0100 : 'MV',
			0x1000 : 'GetPWM',
			0x1200 : 'SetPWM2',
			0x1400 : 'SetPWM4',
			0x2000 : 'GetSpeed',
			0x2200 : 'SetSpeed2',
			0x2400 : 'SetSpeed4',
			0x4000 : 'ReadAll',
			0x4100 : 'ReadBatt',
			0x4200 : 'ReadDist',
			0x4300 : 'ReadFloor',
			0x4400 : 'ReadLight',
		}.get(self.request.cmd, f'0x{self.request.cmd:08x}')
		results = f' {self.results}' if self.results is not None else ''
		return f'<Rply{self.request.id}|{cmd} {self.success}{results}>'
	# end def
# end class

# class ReadBattReply(Reply): #Not implemented yet
#	# # @micropython.native
	# def __init__(self, request, success=False, results=None):
	# 	super().__init__(self, request, False, None)
	# 	self.results = results
	# 	self.success = success
	#end def
# end class

class ReadDistanceReply(Reply):
	# @micropython.native
	def __init__(self, request, success=False, results=None):
		super().__init__(request, False, None)
		if (results is None):
			return
		self.success = success
		self.results = _expand_tuple_list(results, len(results))
	#end def

	# @micropython.native
	def write_payload(self, buffer, offset=0):
		req, res = self.request, self.results # MicroPython var caching
		cmd = req.cmd      # MicroPython var caching
		# Write a response size (update later if needed)
		ustruct.pack_into('<IIIB', buffer, offset,
			13, req.id, cmd, False)

		#Missing required results: return.
		if (cmd != CmdReadDist) or (res is None):
			return 13
		fmt = '<H' + 'f' * len(res)
		size = 15 + len(res) * 4

		if (len(fmt)-2) != len(res):
			print(f'Malformed reply (fmt={fmt}): {self}')
			ustruct.pack_into('<B', buffer, offset+12, False)
			return 13
		# Write results
		ustruct.pack_into(fmt, buffer, offset+13, len(res), *res)
		# Update size
		ustruct.pack_into('<I', buffer, offset, size)
		return size
	#end def
# end class

# class ReadFloorReply(Reply): #Not implemented yet
#	# # @micropython.native
# 	def __init__(self, request, success=False, results=None):
# 		super().__init__(self, request, False, None)
# 		self.results = results
# 		self.success = success
	#end def
# end class

class ReadLightReply(Reply):
	# @micropython.native
	def __init__(self, request, success=False, results=None):
		super().__init__(request, False, None)
		if (results is None):
			return
		self.success = success
		self.results = _expand_tuple_list(results, 8)
	#end def
# end class

class ReadAllReply(Reply):
	# @micropython.native
	def __init__(self, request, batt, dist, floor, light, success=False):
		super().__init__(request, success, None)
		self._batt  = batt
		self._floor = floor
		self._light = _expand_tuple_list(light, 8)
		self._dist  = _expand_tuple_list(dist, len(dist))
	# end def

	# @micropython.native
	def write_payload(self, buffer, offset=0):
		req, dist = self.request, self._dist  # MicroPython var caching
		cmd = req.cmd                         # MicroPython var caching
		# Write a response size (update later if needed)
		ustruct.pack_into('<IIIB', buffer, offset,
			13, req.id, cmd, False)
		if cmd != CmdReadAll: return
		offset+=13
		# f+b battery, 4×ff floor, 8×ff light, H+n×ff dist
		# battery: float + int8_t = 5bytes
		ustruct.pack_into('<fb', buffer, offset, *self._batt)
		offset+=5
		# floor: 4 floats = 16bytes
		ustruct.pack_into('<ffff', buffer, offset, *self._floor)
		offset+=16
		# light: 8×(float+float) = 64bytes
		ustruct.pack_into('<ffffffffffffffff', buffer, offset, *self._light)
		offset+=64
		# distance: uint16_t + n×(float+float)
		# Protocol allows for thousands of reads but we use up to 8
		fmt = '<H' + 'f'*len(dist)
		ustruct.pack_into(fmt, buffer, offset, len(dist)//2, *self._dist)
		# Update size
		size = 162+8*len(dist)
		ustruct.pack_into('<I', buffer, offset, size)
		# Update success
		ustruct.pack_into('<B', buffer, 12, self.success)
		return size
	# end def

	def __str__(self):
		'''For debug purposes only'''
		return f'{super().__str__()} {self._batt} {self._floor} {self._light} {self._dist}'
# end class

# @micropython.native
def _expand_tuple_list(tl, size):
	i, j = 0, 0
	temp = [-1] * (size*2)
	while i < len(tl):
		temp[j  ] = tl[i][0]
		temp[j+1] = tl[i][1]
		i+=1
		j+=2
	return temp
#end def


