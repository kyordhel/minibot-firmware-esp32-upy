#!/usr/bin/env bash

RMSCRIPT="""import os
def rec_del_all(p, filter=''):
    for name, itype, _, _ in os.ilistdir(p):
        rp = f'{p}/{name}'
        if itype == 0x4000:
            rec_del_all(rp)
            os.rmdir(rp)
        elif rp.endswith(filter):
            os.remove(rp)

rec_del_all('.', filter='.py')
"""

if [ -z "$(which mpremote)" ]; then
	echo "Install mpremote fitst, e.g. with apt install micropython-mpremote"
	exit -1
fi

mpremote fs ls &> /dev/null || { echo "No REPL devices connected" ; exit -2 ; }
# if [ "$?" -eq "0" ]; then
# if [ "$(mpremote fs ls &> /dev/null)" -eq "0" ]; then
# 	exit $?
# fi

echo "Updating..."
mpremote exec "$RMSCRIPT"
mpremote fs cp -f main.py :/
mpremote fs cp -f behaviors.py :/
mpremote fs cp -f settings.py :/
mpremote fs cp -rf tcpserver :/
mpremote fs cp -rf minibot :/
mpremote fs mkdir -f :/web
mpremote fs cp -rf web/*.py :/web
mpremote fs mkdir -f :/web/public_html
mpremote fs cp -rf web/public_html/*.css :/web/public_html
mpremote fs cp -rf web/public_html/*.html :/web/public_html
mpremote fs cp -rf web/public_html/*.svg :/web/public_html
if [ -z "$( mpremote fs ls | grep settings.conf )" ]; then
	mpremote fs cp settings.conf :/
else
	echo "Board already has a settings.conf file. Skipping."
fi
echo "Done"
