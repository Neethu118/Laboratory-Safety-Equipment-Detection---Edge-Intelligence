# Raspberry Pi – Device Properties and Capability Assessment

## 1. Introduction

A Raspberry Pi is a single-board computer (SBC) capable of performing local computation, data acquisition, storage and network communication.

It can function as an edge device by collecting data from external sources, processing it locally and transmitting selected information to other devices or remote servers.

This document contains commands to inspect the Raspberry Pi's hardware, operating system, computational resources, interfaces, connectivity and edge-computing capabilities.

**Important:** Run these commands in the terminal of Raspberry Pi OS. If a separate computer is being used as a display, ensure that the terminal is actually running on the Raspberry Pi.

---

# 2. Identify the Device and Operating System

### 2.1 Identify the Raspberry Pi model

```bash
cat /proc/device-tree/model
```

Displays the Raspberry Pi model, such as Raspberry Pi 4 Model B or Raspberry Pi 5 Model B.

### 2.2 Identify the operating system

```bash
cat /etc/os-release
```

Displays:
- Operating system name
- OS version
- Distribution information

### 2.3 Check the kernel version

```bash
uname -a
```

Displays the Linux kernel version and system architecture.

### 2.4 Check processor architecture

```bash
uname -m
```

Common outputs:
- `aarch64`: 64-bit ARM architecture
- `armv7l`: 32-bit ARM architecture

### 2.5 Check hostname

```bash
hostname
```

Displays the device's network hostname.

---

# 3. Processor and Computational Resources

### 3.1 CPU information

```bash
lscpu
```

Displays:
- CPU architecture
- Number of CPU cores
- CPU model
- Thread information
- CPU frequency information

### 3.2 Processor details

```bash
cat /proc/cpuinfo
```

Displays detailed processor information.

### 3.3 RAM availability

```bash
free -h
```

Displays:
- Total RAM
- Used RAM
- Available RAM
- Swap memory

### 3.4 Continuously monitor CPU and memory usage

```bash
top
```

Alternatively:

```bash
htop
```

`htop` may need to be installed:

```bash
sudo apt install htop
```

### 3.5 Check CPU temperature

```bash
vcgencmd measure_temp
```

This works on supported Raspberry Pi configurations with `vcgencmd` available.

### 3.6 Check CPU throttling and undervoltage

```bash
vcgencmd get_throttled
```

A result of `0x0` indicates that no throttling or undervoltage flags have been recorded since boot.

---

# 4. Storage Information

### 4.1 Check available storage

```bash
df -h
```

Displays:
- Total filesystem capacity
- Used storage
- Available storage
- Filesystem mount points

### 4.2 Identify physical storage devices

```bash
lsblk
```

Displays storage devices, partitions and mount points.

### 4.3 Check filesystem information

```bash
lsblk -f
```

Displays filesystem types, labels and UUIDs.

### 4.4 Check available disk space

```bash
du -sh ~
```

Displays the storage occupied by the current user's home directory.

### 4.5 Test local file storage

```bash
echo "Raspberry Pi storage test" > test.txt
cat test.txt
```

This creates a text file and reads it back.

Remove the test file:

```bash
rm test.txt
```

**Capability being evaluated:** Whether the device can store locally acquired data such as CSV files, images, videos and logs.

---

# 5. Data Acquisition and Input Interfaces

Data acquisition refers to collecting information from external sources such as cameras and sensors.

### 5.1 Identify connected USB devices

```bash
lsusb
```

Displays USB devices connected to the Raspberry Pi.

### 5.2 Identify camera devices

```bash
rpicam-hello --list-cameras
```

Lists cameras detected by the Raspberry Pi camera software.

This command is applicable to supported Raspberry Pi OS installations using the `rpicam` utilities.

### 5.3 Capture an image using the camera

```bash
rpicam-still -o test.jpg
```

Captures an image and saves it locally.

### 5.4 Check available video devices

```bash
ls /dev/video*
```

Lists available video device nodes, if present.

### 5.5 Check I2C interfaces

```bash
ls /dev/i2c*
```

I2C is commonly used for communication with sensors and peripheral devices.

If no interface is found, I2C may not be enabled or exposed.

### 5.6 Check serial interfaces

```bash
ls /dev/tty*
```

Lists available serial device interfaces.

UART is commonly used for serial communication with external hardware.

### 5.7 Check GPIO information

```bash
gpioinfo
```

Displays available GPIO lines when the appropriate GPIO utilities are installed.

### 5.8 Check SPI interfaces

```bash
ls /dev/spidev*
```

Lists available SPI device interfaces.

**Capability being evaluated:** Whether the Raspberry Pi can interface with external cameras, sensors and other input devices.

Note that the presence of an interface does not guarantee that a connected peripheral is working. Actual acquisition should be tested.

---

# 6. Network and Internet Connectivity

### 6.1 Identify network interfaces

```bash
ip link
```

Displays available network interfaces, such as Ethernet and Wi-Fi.

### 6.2 Identify assigned IP addresses

```bash
hostname -I
```

Displays IP addresses assigned to the Raspberry Pi.

### 6.3 Display detailed network configuration

```bash
ip addr
```

Displays IP addresses and network interface information.

### 6.4 Check Wi-Fi connection

```bash
iw dev
```

Displays available wireless interfaces.

To check the currently connected Wi-Fi network:

```bash
iwgetid
```

### 6.5 Test internet connectivity using an IP address

```bash
ping -c 4 1.1.1.1
```

Tests whether the Raspberry Pi can reach an external IP address.

### 6.6 Test DNS resolution

```bash
ping -c 4 google.com
```

Tests hostname resolution and connectivity.

### 6.7 Test HTTPS connectivity

```bash
curl -I https://www.google.com
```

Checks whether the Raspberry Pi can establish an HTTPS connection to an external website.

**Capability being evaluated:** Whether the Raspberry Pi has network connectivity and can communicate with external servers.

---

# 7. Data Communication and Server Connectivity

Communication protocols allow the Raspberry Pi to exchange information with other devices and servers.

### 7.1 Check whether Python is installed

```bash
python3 --version
```

### 7.2 Check whether the Requests library is installed

```bash
python3 -c "import requests; print('Requests is available')"
```

If unavailable, create a virtual environment:

```bash
python3 -m venv edge-env
source edge-env/bin/activate
pip install requests
```

### 7.3 Test sending data to an external server

Create a Python file:

```bash
nano server_test.py
```

Enter:

```python
import requests

data = {
    "device": "Raspberry Pi",
    "temperature": 28.5,
    "status": "working"
}

response = requests.post(
    "https://httpbin.org/post",
    json=data,
    timeout=10
)

print("Status code:", response.status_code)
print("Server response:", response.json())
```

Run:

```bash
python3 server_test.py
```

A successful HTTP response demonstrates that the Raspberry Pi can send structured data to an external HTTP endpoint and receive a response.

This is a connectivity test using a public testing service, not a test of your own production server.

### 7.4 Test TCP connectivity to a server

```bash
nc -vz google.com 443
```

Checks whether a TCP connection can be established to port 443.

The `netcat` utility may need to be installed:

```bash
sudo apt install netcat-openbsd
```

### 7.5 Check installed network-related tools

```bash
which curl
which wget
which nc
```

**Capability being evaluated:** Whether the Raspberry Pi can communicate with other devices and remote servers using network protocols.

---

# 8. Software and Programming Environment

### 8.1 Check Python

```bash
python3 --version
```

### 8.2 Check pip

```bash
pip3 --version
```

### 8.3 Check installed Python packages

```bash
pip3 list
```

### 8.4 Check Git

```bash
git --version
```

### 8.5 Check GCC compiler

```bash
gcc --version
```

### 8.6 Check installed applications

```bash
dpkg --get-selections
```

### 8.7 Check available system services

```bash
systemctl --type=service --state=running
```

**Capability being evaluated:** Whether the device provides the software environment needed to develop and execute data acquisition, processing and communication applications.

---

# 9. System Health and Reliability

### 9.1 Check uptime

```bash
uptime
```

Displays how long the Raspberry Pi has been running.

### 9.2 Check CPU load

```bash
cat /proc/loadavg
```

Displays system load averages.

### 9.3 Check operating system logs

```bash
journalctl -b -p err
```

Displays error-level logs from the current boot.

### 9.4 Check memory information

```bash
cat /proc/meminfo
```

Displays detailed memory statistics.

### 9.5 Check CPU temperature (alternative)

```bash
cat /sys/class/thermal/thermal_zone0/temp
```

Returns temperature in millidegrees Celsius on systems exposing this thermal zone.

---

# 10. Understanding the Edge Computing Capabilities

The Raspberry Pi's suitability as an edge device can be evaluated through the following capabilities.

| Capability | Required components | How to verify |
|---|---|---|
| Data acquisition | Camera, USB, CSI, GPIO, I2C or SPI | Camera/sensor acquisition test |
| Local processing | CPU and RAM | Run a processing application |
| AI/ML inference | Suitable CPU/GPU/NPU and RAM | Execute a trained model |
| Local storage | Writable SD card or SSD | Save and retrieve a file |
| Device-to-device communication | Network interface or physical communication bus | Test communication between devices |
| Server communication | Network interface and connectivity | HTTP POST or MQTT test |
| Real-time processing | Sufficient computational resources | Measure processing latency |
| Security | OS security and communication mechanisms | Inspect authentication, permissions and encryption |
| Reliability | Power, cooling and stable software | Monitor temperature, uptime and throttling |

---

# 11. Important Distinction: Hardware and Software Capabilities

The functionality of an edge device depends on three layers:

1. **Hardware:** Physical components such as CPU, RAM, storage, camera interfaces and network adapters.
2. **Operating system and drivers:** Software that makes the hardware accessible to applications.
3. **Application software:** Programs that acquire, process, store and transmit data.

For example, a Raspberry Pi may have a USB port, but a camera application still needs compatible drivers and software to access the camera.

Similarly, having an Ethernet or Wi-Fi interface does not automatically mean an application can transmit data. Network connectivity and suitable communication software are both required.

---

# 12. Final Edge Device Assessment

After executing the commands, document the following properties of your Raspberry Pi:

| Property | Observed value |
|---|---|
| Raspberry Pi model | To be measured |
| Operating system | To be measured |
| OS version | To be measured |
| CPU architecture | To be measured |
| CPU cores | To be measured |
| RAM capacity | To be measured |
| Available storage | To be measured |
| Camera connectivity | To be tested/recorded |
| USB interfaces | To be measured |
| GPIO availability | To be measured |
| I2C availability | To be measured |
| SPI availability | To be measured |
| UART availability | To be measured |
| Ethernet connectivity | To be tested |
| Wi-Fi connectivity | To be tested |
| Internet connectivity | To be tested |
| HTTPS communication | To be tested |
| HTTP data transmission | To be tested |
| Local data storage | To be tested |
| AI/ML inference capability | To be tested |
| Operating temperature | To be measured |

## Conclusion

A Raspberry Pi can function as an edge computing device by acquiring data from connected sensors or cameras, processing information locally, storing data and communicating with remote servers.

Its actual capabilities and limitations should be established by inspecting its hardware specifications and conducting practical tests rather than assuming that every feature is supported.

**Note:** Some commands depend on the Raspberry Pi model, Raspberry Pi OS version, enabled interfaces and installed utilities. A missing command or device node does not necessarily mean that the hardware is unsupported; the relevant software or interface may simply need configuration.