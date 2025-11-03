import gc
import os
import re
import sys
import usocket
from _thread import start_new_thread
from micropython import const
from time import ticks_ms, sleep_ms

_OK_TEMPLATE = const('''HTTP/1.1 200 OK\r
Content-Type: {0}\r
Transfer-Encoding: chunked\r
Connection: close\r\n''')

_ERR_TEMPLATE = const('''HTTP/1.1 {0} {1}
Content-Length: {2}
Connection: Close
Content-Type: text/html; charset=iso-8859-1

<!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML 2.0//EN">
<html><head><title>{0} {1}</title></head>
<body><h1>{1}</h1>{3}</body></html>
''')

_MIME_TYPES = {
	b'txt'   : const('text/plain'),
	b'css'   : const('text/css'),
	b'htm'   : const('text/html'),
	b'html'  : const('text/html'),
	b'js'    : const('text/javascript '),
	b'jpg'   : const('image/jpeg'),
	b'jpeg'  : const('image/jpeg'),
	b'webp'  : const('image/webp'),
	b'png'   : const('image/png'),
	b'svg'   : const('image/svg+xml'),
}

def start(nic, cmd_handler, run_async=True):
	s = Webserver.get_instance(nic)
	s.set_cmd_handler(cmd_handler)
	s.start(run_async)
# end def

class Webserver:
	_instance = None

	# @micropython.native
	def __init__(self, nic):
		self._ip      = nic.ifconfig()[0]
		self._sckt    = None
		self._session = None
		self._cmdh    = None
	#end def

	# @micropython.native
	def start(self, run_async=True):
		if self._sckt is not None: return
		sckt = self._sckt = usocket.socket(usocket.AF_INET, usocket.SOCK_STREAM)
		sckt.setsockopt(usocket.SOL_SOCKET, usocket.SO_REUSEADDR, 1)
		sckt.bind( (self._ip, 80) )
		if run_async:
			start_new_thread(self._serve_web_poll, (sckt, self._cmdh))
		else:
			self._serve_web_poll(sckt, self._cmdh)
	#end def

	# @micropython.native
	def set_cmd_handler(self, fun):
		self._cmdh = fun
	# end def

	@staticmethod
	def get_instance(nic=None):
		if Webserver._instance is None:
			Webserver._instance = Webserver(nic)
		return Webserver._instance
	#end def

	# @micropython.native
	def _serve_web_poll(self, sckt, cmdh):
		serve_web_request = self._serve_web_request # Micropython var caching
		accept_connection = self._accept_connection # Micropython var caching
		send_buff = bytearray(512)
		# recv_buff = bytearray(512)

		sckt.listen(5)
		print(f'Listening on {self._ip}:80')

		while True:
			cnn = accept_connection(sckt)
			if cnn is None: continue
			# request = self._fetch_request(cnn, recv_buff)
			request = self._fetch_request(cnn)
			if request is not None:
				serve_web_request(cnn, request, cmdh, send_buff)
			cnn.close()
			cnn = None
			gc.collect()
			sleep_ms(100)
	#end def

	# @micropython.native
	def _accept_connection(self, sckt):
		cnn = None
		# print(f'Free memory: {gc.mem_free()//1024}kb')
		try:
			cnn, addr = sckt.accept()
			print(f'Web client connected from {str(addr)}')
		except Exception as e:
			sys.print_exception(e)
		# end try
		return cnn
	# end def

	# @micropython.native
	def _fetch_request(self, cnn):
		received = cnn.recv(512)
		# Shortest allowed request is 'GET / HTTP1.1...'
		if (len(received) < 10) or (received[0:4] != b'GET '): return None
		cc = 4
		while (cc < len(received)) and (received[cc] != 0x20):
			cc+=1
		if cc == 4: return None
		return received[4:cc]
	# end def

	# @micropython.native
	def _serve_web_request(self, cnn, request, cmdh, send_buff):
		try:
			if request.startswith(b'/minibot?cmd'):
				self._handle_command(cnn, request, cmdh, send_buff)
			else:
				self._serve_file(cnn, request, send_buff)
		except Exception as e:
			sys.print_exception(e)
			_serve_error(cnn, 500, b'Internal Server Error', e)
		# end try
	#end def

	# @micropython.native
	def _handle_command(self, cnn, query, cmdh, send_buff):
		# '/minibot?cmd={command}[&args=...]'
		query = query[13:]
		if b'&' in query:
			cmd, args = query.split(b'&', 1)
			args = _url_decode(args[5:]).split()
		else:
			cmd, args = query, None

		res = b'Failed to execute {}, {}. Unhandled.'.format(cmd, args)
		try:
			if cmdh: res = cmdh(cmd, args)
		except Exception as e:
			sys.print_exception(e)
		try:
			cnn.sendall( str(res) )
		except Exception as e:
			sys.print_exception(e)
	# end def

	# @micropython.native
	def _serve_file(self, cnn, request, send_buff):
		file = _get_file_from_request(request)
		# 1. Check file exists. If not, send 404
		try:
			file_size = os.stat(file)[6]
		except Exception as e:
			sys.print_exception(e)
			_serve_error(cnn, 404, b'Not Found')
			return

		# 2. Get mime to form header
		mime = self._get_mime(file)

		# 3. Set socket timeout
		cnn.settimeout(2)
		# with open(file, b'r') as f:
		# 	cnn.sendall(f.read())

		# 4. Send header
		if not self._send_OK_hdr(cnn, mime): return

		# 5. Send raw file
		self._serve_file_raw(cnn, file, file_size, send_buff)
	# end def

	def _get_mime(self, file):
		cc = len(file)
		while (cc > 0) and (file[cc-1] != 0x2e): cc-= 1
		ext  = file[cc:] if cc < len(file) else None
		return _MIME_TYPES.get(ext, b'application/octet-stream')
	# end def

	# @micropython.native
	def _send_OK_hdr(self, cnn, mime):
		try:
			cnn.sendall( _OK_TEMPLATE.format(mime) )
		except Exception as e:
			sys.print_exception(e)
			return False
		return True
	# end def

	def _serve_file_raw(self, cnn, file, file_size, send_buff):
		print('serving file:', file, end='')
		f = open(file, b'rb')
		while True:
			rc = f.readinto(send_buff)
			if rc == 0: break
			cnn.write( b'\r\n{:x}\r\n'.format(rc) )
			if rc < len(send_buff):
				cnn.sendall( send_buff[:rc] )
			else: cnn.sendall( send_buff )
			print('.', end='')
		cnn.write( b'\r\n0\r\n\r\n' )
		f.close()
		cnn.close()
		print(' Done')
	# end def
# end class

@micropython.native
def _serve_error(cnn, http_error_code, label, e=None):
	pre = b'<pre>{}</pre>'.format( str(e) ) if e else b''
	payload = _ERR_TEMPLATE.format(http_error_code, label, b'{0}', pre)
	payload = payload.format(len(payload)+3)
	try:
		cnn.sendall(payload)
	except Exception as e:
		sys.print_exception(e)
# end def

@micropython.native
def _get_file_from_request(request):
	if request in [b'/', b'/index.htm']:
		request = b'/index.html'
	return b'/web/public_html' + request
# end def

_rxurldec = re.compile(r'%([0-9A-Fa-f][0-9A-Fa-f])')

@micropython.native
def _url_hex2chr_rep(m):
	return chr(int(m.group(1), 16))

@micropython.native
def _url_decode(s):
	return _rxurldec.sub(_url_hex2chr_rep, s)
# end def


