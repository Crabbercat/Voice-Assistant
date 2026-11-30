
import logging

from gpiozero import AngularServo

from app.devices.base import BaseDevice

logger = logging.getLogger(__name__)

SERVO_PIN = 27
DOOR_OPEN_ANGLE = 100
DOOR_CLOSE_ANGLE = 0


class ServoDoor(BaseDevice):
    def __init__(
        self,
        device_id="door",
        name="Cửa",
        room="Phòng khách",
    ):
        super().__init__(device_id, name, room)

        self._servo = AngularServo(
            SERVO_PIN,
            min_angle=0,
            max_angle=180,
            min_pulse_width=0.0008,
            max_pulse_width=0.0022,
            frame_width=0.02,
            initial_angle=None,
        )

        self.is_on = False

        logger.info("Servo initialized on GPIO%d", SERVO_PIN)

    def turn_on(self):
        self._servo.angle = DOOR_OPEN_ANGLE
        self.is_on = True
        logger.info("Door opened: %d degrees", DOOR_OPEN_ANGLE)

    def turn_off(self):
        self._servo.angle = DOOR_CLOSE_ANGLE
        self.is_on = False
        logger.info("Door closed: %d degrees", DOOR_CLOSE_ANGLE)

    def close(self):
        self._servo.close()
