import gc
import re
import usocket
from _thread import start_new_thread
from micropython import const

_sckt = None
_ip   = None
_cmdh = None
_ERR_TEMPLATE = const('''HTTP/1.1 {0} {1}
Content-Length: {2}
Connection: Close
Content-Type: text/html; charset=iso-8859-1

<!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML 2.0//EN">
<html><head><title>{0} {1}</title></head>
<body><h1>{1}</h1>{3}</body></html>
''')

def start(nic):
	global _sckt, _ip
	_sckt = usocket.socket(usocket.AF_INET, usocket.SOCK_STREAM)
	_ip = nic.ifconfig()[0]
	_sckt.bind( (_ip, 80) )
	start_new_thread(_webserver_task, [])
# end def

def set_cmd_handler(fun):
	global _cmdh
	_cmdh = fun
# end def

def _webserver_task():
	_sckt.listen()
	print(f'Listening on {_ip}:80')
	while True:
		_serve_web()
# end def

def _serve_web():
	cnn, addr = _sckt.accept()
	# print(f'Web client connected from {str(addr)}')
	request = cnn.recv(1024).decode('utf-8')
	# print(f'Web request: { request.split("\r")[0] }')
	try:
		_handle_request(cnn, request)
	except Exception as e:
		import sys
		sys.print_exception(e)
		_serve_error(cnn, 500, 'Internal Server Error', e)
	cnn.close()
	gc.collect()
	# print(f'[Serve web] Free memory: {gc.mem_free()//1024}kb')
# end def

def _serve_file(cnn, request):
	file = _get_file_from_request(request)
	try:
		with open('/web/public_html' + file, 'rb') as f:
			chunk = f.read(2048)
			while chunk:
				cnn.send(chunk)
				chunk = f.read(2048)
	except Exception as e:
		import sys
		sys.print_exception(e)
		_serve_error(cnn, 404, 'Not Found')
		return
# end def

def _serve_error(cnn, http_error_code, label, e=None):
	pre = f'<pre>{ str(e) }</pre>' if e else ''
	payload = _ERR_TEMPLATE.format(http_error_code, label, '{0}', pre)
	payload = payload.format(len(payload)+3)
	cnn.send(payload)
# end def

def _handle_request(cnn, request):
	method, query, tail = request.split(' ', 2)
	if query.startswith('/minibot?cmd'):
		_handle_command(cnn, query)
	elif method == 'GET':
		_serve_file(cnn, request)
# end def

def _handle_command(cnn, query):
	# '/minibot?cmd={command}[&args=...]'
	query = query[13:]
	if '&' in query:
		cmd, args = query.split('&', 1)
		args = _url_decode(args[5:]).split()
	else:
		cmd, args = query, None

	res = _execute(cmd, args)
	cnn.send( str(res) )
# end def

def _get_file_from_request(request):
	if not request.startswith('GET /'):
		return None
	file = request.split(' ', 2)[1]
	if file in ['/', '/index.htm']:
		file = '/index.html'
	return file
# end def

def _get_payload(file):
	try:
		with open('/web/public_html' + file, 'r') as f:
			payload = f.read()
			return payload
	except Exception as e:
		import sys
		sys.print_exception(e)
		return None
# end def

def _execute(cmd, args):
	if _cmdh: return _cmdh(cmd, args)
	return f'Failed to execute {cmd}, {args}. Unhandled.'
# end def

_rxurldec = re.compile(r'%([0-9A-Fa-f][0-9A-Fa-f])')

def _url_hex2chr_rep(m):
	return chr(int(m.group(1), 16))

def _url_decode(s):
	return _rxurldec.sub(_url_hex2chr_rep, s)
# end def


