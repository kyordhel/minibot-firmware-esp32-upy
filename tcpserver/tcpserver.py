import gc
import select
import usocket
import ustruct
from micropython import const

from _thread import start_new_thread
from _thread import allocate_lock

from tcpserver.reqrep import *
from tcpserver.constants import *



def start(nic, port, cmd_handler):
	s = Server.get_instance(nic, port)
	s.set_cmd_handler(cmd_handler)
	s.start()
# end def

class Server:
	_instance = None

	# @micropython.native
	def __init__(self, nic, port):
		self._port     = port
		self._ip       = nic.ifconfig()[0]
		self._sckt     = None
		self._sessions = {}
		self._queue    = SyncQueue(5)
		self._cmdh     = None
	#end def

	# @micropython.native
	def start(self):
		if self._sckt is not None: return
		sckt = self._sckt = usocket.socket(usocket.AF_INET, usocket.SOCK_STREAM)
		sckt.bind( (self._ip, self._port) )
		start_new_thread(self._accept_task, (sckt, self._queue))
		start_new_thread(self._main_task, (self._queue, self._cmdh))
	#end def

	# @micropython.native
	def _main_task(self, q, cmdh):
		buff = bytearray(256)
		while True:
			req = q.dequeue()
			try:
				print(f'[MT] Got {req}')
				rply = cmdh(req)
				print(f'[MT] Gen {rply}')
			except Exception as e:
				import sys
				sys.print_exception(e)
				rply = None
			# end try

			try:
				if rply is None: rply = Reply(req, False)
				size = rply.write_payload(buff, 0)
			except Exception as e:
				import sys
				sys.print_exception(e)
				continue
			# end try

			try:
				req.src.send(buff[:size])
			except Exception as e:
				import sys
				sys.print_exception(e)
				rply = None
			# end try
			gc.collect()
			print(f'Free memory: {gc.mem_free()//1024}kb')
		# end while
	#end def

	# @micropython.native
	def _accept_task(self, sckt, q):
		sckt.listen()
		print(f'Listening on {self._ip}:{self._port}')
		while True:
			gc.collect()
			print(f'Free memory: {gc.mem_free()//1024}kb')
			try:
				cnn, addr = sckt.accept()
				self._create_session(cnn, addr, q)
				print(f'Tcp client connected from {str(addr)}')
			except Exception as e:
				import sys
				sys.print_exception(e)
			# end try
	# end def

	# @micropython.native
	def _create_session(self, cnn, addr, queue):
		self._sessions[Session.nextId] = Session(self, cnn, addr, queue)
	# end def

	# @micropython.native
	def drop_session(self, ssid):
		self._sessions[ssid] = None
		del self._sessions[ssid]
	# end def

	# @micropython.native
	def set_cmd_handler(self, fun):
		self._cmdh = fun
	# end def

	@staticmethod
	def get_instance(nic=None, port=None):
		if Server._instance is None:
			Server._instance = Server(nic, port)
		return Server._instance
	#end def
#end class

class Session():
	nextId = 0

	# @micropython.native
	def __init__(self, parent, cnn, addr, queue):
		self._sid  = Session.nextId
		Session.nextId+=1
		cnn.setblocking(True)
		self._srvr = parent
		self._cnn  = cnn
		self._addr = addr
		self._q    = queue
		# Shortest command is: size + id + cmd = 12bytes
		# Longest binary command is SetSpeed4: HDR+4floats = 28bytes
		# Longest command in string with 8 decimals per float would
		# consume HDR+4×11bytes+3×1byte-pads+NULL = 59
		# Full sensor is: battery, floor, light, distance
		# HDR + 5 + 4×4 + 8×8 + 8*8 = HDR + 149 = 162bytes
		self._buff = CircularBuffer(256)
		self._tmpb = bytearray(32) # Temporary buffer
		start_new_thread(self._poll, tuple())
	# end def

	# @micropython.native
	def send(self, data):
		cnn = self._cnn
		if cnn is None: return
		cnn.write(data)
	# end def

	# @micropython.native
	def __destroy(self):
		try: self._cnn.close()
		except: pass
		self._srvr.drop_session(self._sid)
		self._cnn = None
	# end def

	def _poll(self):
		# MicroPython var caching
		cnn, buff, q = self._cnn, self._buff, self._q
		ok = True
		while ok:
			try:
				buff.write( cnn.recv(256) )
			except Exception as e:
				import sys
				sys.print_exception(e)
				self.__destroy()
				return
			if buff.size() < 4: continue
			ok = self._handle_received(buff, q)
		#end while
	# end def

	# @micropython.native
	def _handle_received(self, buff, q):
		while buff.size() > 3:
			# 1. Peek Header (4 bytes): The size of the message
			msgsize = ustruct.unpack_from( '<I', buff.peek(4) )[0]
			# 2. Validate size
			# 2.1. Close socket when message is too large (error?)
			if msgsize > buff.capacity():
				self.__destroy()
				return False
			# 2.2. Incomplete message, return to fecth more data
			if buff.size() < msgsize: return True
			# 2.3. Discard messages smaller than 12 bytes.
			if msgsize < 12:
				buff.discard(msgsize)
				continue
			# 3. Directly parse the message. More complex but also more efficient
			buff.discard(4) # Discard size (already read)
			req = self._parse_payload(buff, msgsize)
			# 4. Enqueue for execution
			if req is not None:
				print(f'Received {req}')
				q.enqueue(req)
		return True
	# end def

	@micropython.native
	def _parse_payload(self, buff, size):
		req = None
		tbuff = self._tmpb # Temporary buffer to save memory
		# 1. Read Command Id and Command (32bit each)
		buff.read_into(tbuff, 8)
		reqId, cmd = ustruct.unpack_from( '<II', tbuff )
		# 2. Validate payload size based on command
		if cmd in (CmdGetPWM, CmdGetSpeed, CmdReadAll,
		           CmdReadBatt, CmdReadDist, CmdReadFloor, CmdReadLight):
			args = None
			req = Request(self, reqId, cmd, args)
		elif cmd in (CmdMV, CmdSetPWM2, CmdSetSpeed2):
			buff.read_into(tbuff, 8)
			args = ustruct.unpack_from( '<ff', tbuff )
			req = Request(self, reqId, cmd, args)
		elif cmd in (CmdSetPWM4, CmdSetSpeed4):
			buff.read_into(tbuff, 16)
			args = ustruct.unpack_from( '<ffff', tbuff )
			req = Request(self, reqId, cmd, args)
		# Unsupported commands yield an automatic failure reply
		else:
			self._cnn.send(ustruct.pack('<IIIB', 13, reqId, cmd, False))
		return req
	# end def
# end class

class SyncQueue:
	# @micropython.native
	def __init__(self, capacity):
		self._cap  = capacity # The buffer capacity
		self._buff = [None] * capacity
		self._size = 0 # Characters are pending to be read
		self._head = 0
		self._tail = 0
		self._sitm = Semaphore(0)
		self._sspc = Semaphore(capacity)
		self._lock = allocate_lock()
	#end def

	# @micropython.native
	def capacity(self):
		return self._capacity
	#end def

	# @micropython.native
	def size(self):
		return self._size
	#end def

	@micropython.native
	def enqueue(self, itm):
		self._sspc.acquire()
		self._lock.acquire()
		self._buff[self._tail] = itm
		self._tail = (self._tail+1) % self._cap
		self._size+= 1
		self._sitm.release()
		self._lock.release()
	#end def

	@micropython.native
	def dequeue(self):
		self._sitm.acquire()
		self._lock.acquire()
		itm = self._buff[self._head]
		self._head = (self._head+1) % self._cap
		self._size-= 1
		self._sspc.release()
		self._lock.release()
		return itm
	#end def
#end class


class CircularBuffer:
	# @micropython.native
	def __init__(self, capacity):
		self._cap  = capacity # The buffer capacity
		self._size = 0 # Characters are pending to be read
		self._rhdr = 0
		self._whdr = 0
		self._buff = bytearray(capacity)
	# end def

	# @micropython.native
	def __len__(self):
		return self._size
	# end def

	# @micropython.native
	def __str__(self):
		return f'<CircularBuffer|size={self._size}|capacity={self._cap}>'
	# end def

	# @micropython.native
	def __repr__(self):
		'''Slow & Mem consumming. For debug purposes only'''
		s = ''
		for i in range(self._size):
			c = self._buff[(self._rhdr + i) % self._cap]
			s+= chr(c)
		return s
	# end def

	# @micropython.native
	def capacity(self):
		return self._cap
	# end def

	# @micropython.native
	def size(self):
		return self._size
	# end def

	# @micropython.native
	def discard(self, count):
		count = min(count, self._size)
		self._rhdr = (self._rhdr + count) % self._cap
		self._size-= count
	# end def

	@micropython.native
	def write(self, data):
		buff, cap = self._buff, self._cap # MicroPython var caching
		rhdr, whdr, size = self._rhdr, self._whdr, self._size # MicroPython var caching

		for b in data:
			buff[whdr] = b
			whdr = (whdr + 1) % cap
			if size < cap: size+=1
			else: rhdr = (rhdr + 1) % cap

		self._rhdr, self._whdr, self._size = rhdr, whdr, size # Cached var update
	# end def

	@micropython.native
	def peek(self, count:int=1):
		buff,  cap = self._buff, self._cap  # MicroPython var caching
		rhdr, size = self._rhdr, self._size # MicroPython var caching

		if size < 1: return None
		count = min(count, size)
		if count == 1: return buff[rhdr]
		res = bytearray(count)
		for i in range(count):
			res[i] = buff[(rhdr + i) % cap]
		return res
	# end def

	@micropython.native
	def read(self, count:int=1):
		if self._size < 1: return None

		buff,  cap = self._buff, self._cap  # MicroPython var caching
		rhdr, size = self._rhdr, self._size # MicroPython var caching

		count = min(count, size)
		if count == 1: res = buff[rhdr]
		else:
			res = bytearray(count)
			for i in range(count):
				res[i] = buff[(rhdr + i) % cap]
		rhdr = (rhdr + count) % cap
		size-= count

		self._rhdr, self._size = rhdr, size # Cached var update
		return res
	# end def

	@micropython.native
	def read_into(self, storage, count, offset=0):
		buff,  cap = self._buff, self._cap  # MicroPython var caching
		rhdr, size = self._rhdr, self._size # MicroPython var caching

		count = min(count, size)
		for i in range(count):
			storage[offset + i] = buff[rhdr]
			rhdr = (rhdr + 1) % cap
		size-= count

		self._rhdr, self._size = rhdr, size # Cached var update
	# end def

# end class

class Semaphore:
	@micropython.native
	def __init__(self, value=0):
		self._critreglk = allocate_lock()
		self._waitnzlk  = allocate_lock()
		self._count     = max(value, 0)
		if value == 0:
			self._waitnzlk.acquire()
	# end def

	@micropython.native
	def acquire(self):
		critreglk = self._critreglk # MicroPython var caching
		# 1. Enter critical region
		critreglk.acquire()
		# 2. If counter is zero, can't decrement. Block the call
		while self._count == 0:
			critreglk.release()
			self._waitnzlk.acquire()
			critreglk.acquire()
		# 3. Counter is [no longer] zero. Decrement
		self._count-= 1
		# 4. Leave critical region
		critreglk.release()
	# end def

	@micropython.native
	def release(self):
		# 1. Enter critical region
		self._critreglk.acquire()
		# 2. If counter is zero, signal waiters
		if self._waitnzlk.locked():
			self._waitnzlk.release()
		# 3. Increment counter
		self._count+= 1
		# 4. Leave critical region
		self._critreglk.release()
	# end def
# end class

