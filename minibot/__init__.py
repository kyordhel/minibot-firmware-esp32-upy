__all__ = ['init']
from minibot.base import Base
from minibot.sensors import Sensors
from minibot.minibot import *
from machine import I2C, Pin

def init(sda=Pin(21), scl=Pin(22)):
	global base, sensors
	i2c     = I2C(1, scl=scl, sda=sda, freq=400000)
	base    = Base.get_instance(i2c)
	base.stop()
	sensors = Sensors.get_instance(i2c)
