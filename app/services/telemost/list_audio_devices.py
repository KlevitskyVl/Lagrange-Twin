import sounddevice as sd

for i, device in enumerate(sd.query_devices()):
    print(f"[{i}] {device['name']} | in={device['max_input_channels']} out={device['max_output_channels']}")
