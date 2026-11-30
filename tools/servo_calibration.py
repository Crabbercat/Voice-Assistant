def main():
    import time
    from gpiozero import AngularServo

    SERVO_PIN = 27

    servo = AngularServo(
        SERVO_PIN,
        min_angle=0,
        max_angle=180,
        min_pulse_width=0.0008,
        max_pulse_width=0.0022,
        frame_width=0.02,
        initial_angle=None,
    )

    try:
        print("Servo calibration test")

        while True:
            value = input("Angle 0-180 or q: ").strip().lower()

            if value == "q":
                break

            try:
                angle = float(value)
            except ValueError:
                print("Invalid angle")
                continue

            if 0 <= angle <= 180:
                servo.angle = angle
                print(f"Target: {angle} degrees")
                time.sleep(1.5)
            else:
                print("Angle must be 0-180")

    except KeyboardInterrupt:
        pass

    finally:
        servo.angle = None
        servo.close()
        print("Servo released")


if __name__ == "__main__":
    main()
