# Raspberry Pi – Workload Testing and Scalability Assessment

## 1. What is Workload Testing?

Workload testing involves deliberately increasing the amount of work performed by an edge device and observing how its performance changes.

For example, if a Raspberry Pi is running a vehicle detection application using a camera, workload testing can help determine:

- How many camera streams it can process simultaneously.
- How much CPU and RAM are required.
- Whether processing latency increases with additional workload.
- Whether the device can maintain the required FPS.
- Whether the device overheats under sustained workloads.
- At what point the device becomes unable to handle additional workloads.

The objective is to identify the maximum workload the Raspberry Pi can handle while maintaining acceptable performance.

---

# 2. Establish a Baseline

Before increasing the workload, run the existing application under normal operating conditions.

For example:

- One camera.
- Resolution: 640 × 480.
- Input frame rate: 10 FPS.
- One vehicle detection model.

While the application is running, open another terminal and execute the following commands.

### 2.1 Monitor CPU and memory utilization

```bash
top
```

Alternatively:

```bash
htop
```

Displays:
- CPU utilization.
- Memory utilization.
- Running processes.
- Resource consumption by individual processes.

Install `htop` if necessary:

```bash
sudo apt install htop
```

### 2.2 Check memory utilization

```bash
free -h
```

Displays total, used and available RAM and swap memory.

### 2.3 Check CPU temperature

```bash
vcgencmd measure_temp
```

Displays the current CPU temperature.

### 2.4 Check CPU throttling

```bash
vcgencmd get_throttled
```

Checks whether the Raspberry Pi has experienced CPU throttling or undervoltage.

### 2.5 Monitor memory continuously

```bash
watch -n 1 free -h
```

Refreshes memory information every second.

### 2.6 Monitor CPU temperature continuously

```bash
watch -n 2 vcgencmd measure_temp
```

Refreshes temperature information every two seconds.

### 2.7 Monitor CPU throttling continuously

```bash
watch -n 2 vcgencmd get_throttled
```

### 2.8 Monitor system resource statistics

```bash
vmstat 1
```

Displays system statistics at one-second intervals, including:
- CPU activity.
- Memory usage.
- Swap activity.
- Processes.
- Input/output activity.

### 2.9 Record application performance

In addition to system-level measurements, record the performance of the actual application.

For a camera-based detection application, record:

- Input FPS.
- Processing FPS.
- Average inference time.
- Average end-to-end latency.
- Number of dropped frames.

These measurements establish the baseline performance of the device.

---

# 3. Increase the Computational Workload

After establishing the baseline, gradually increase the workload.

For a camera-based application, workload can be increased by changing resolution, FPS and the number of simultaneous camera streams.

### 3.1 Resolution test

Keep the number of cameras and input FPS constant while increasing image resolution.

Example:

| Test | Number of cameras | Resolution | Input FPS |
|---|---:|---|---:|
| Test 1 | 1 | 640 × 480 | 10 |
| Test 2 | 1 | 1280 × 720 | 10 |
| Test 3 | 1 | 1920 × 1080 | 10 |

**Purpose:** Determine how increasing image resolution affects computational requirements, memory consumption and processing latency.

### 3.2 Frame-rate test

Keep the number of cameras and resolution constant while increasing input FPS.

| Test | Number of cameras | Resolution | Input FPS |
|---|---:|---|---:|
| Test 1 | 1 | 640 × 480 | 10 |
| Test 2 | 1 | 640 × 480 | 15 |
| Test 3 | 1 | 640 × 480 | 20 |
| Test 4 | 1 | 640 × 480 | 30 |

**Purpose:** Determine how many frames the Raspberry Pi can process per second without accumulating excessive latency or dropping frames.

### 3.3 Multiple-camera test

Gradually increase the number of simultaneous camera streams.

| Test | Number of cameras | Resolution | Input FPS per camera |
|---|---:|---|---:|
| Test 1 | 1 | 640 × 480 | 10 |
| Test 2 | 2 | 640 × 480 | 10 |
| Test 3 | 3 | 640 × 480 | 10 |
| Test 4 | 4 | 640 × 480 | 10 |

**Purpose:** Evaluate the device's ability to handle multiple simultaneous data streams.

Ensure that the additional cameras are actually connected and that the application processes their streams concurrently.

---

# 4. Measure Processing Performance

The following metrics should be recorded during each workload test.

| Metric | Unit | What it measures |
|---|---|---|
| CPU utilization | % | Percentage of processor capacity being used |
| RAM utilization | MB / GB or % | Amount of memory consumed |
| Processing FPS | Frames/second | Number of frames processed per second |
| Input FPS | Frames/second | Number of frames received from the camera |
| Average latency | ms | Average time required to process a frame |
| Dropped frames | Count or % | Frames that are not processed successfully or on time |
| Temperature | °C | Device operating temperature |
| Network bandwidth | Mbps | Amount of data transferred over the network |

### 4.1 Processing FPS

Processing FPS indicates how many frames the application actually processes per second.

For example:

- Camera input: 20 FPS.
- Model processing: 8 FPS.

This indicates that the application is unable to process incoming frames at the same rate they arrive.

### 4.2 Processing latency

Latency measures the time taken to complete processing.

For example:

- Average processing time: 100 ms.
- Average processing latency: 100 ms, if measured from frame arrival to completed processing.

For multiple processing stages, measure end-to-end latency separately from model inference time.

### 4.3 Dropped frames

Dropped frames indicate that some incoming frames are not processed or are discarded.

For example:

- Frames received: 1,000.
- Frames processed: 800.
- Frames dropped or discarded: 200.

The exact dropped-frame calculation should account for any intentional frame skipping by the application.

---

# 5. Synthetic Workload Testing

Apart from testing the actual application, synthetic workload testing can help evaluate the hardware's behaviour under controlled CPU and memory pressure.

## 5.1 Install stress-ng

```bash
sudo apt update
sudo apt install stress-ng
```

## 5.2 CPU stress test with one worker

```bash
stress-ng --cpu 1 --timeout 60s --metrics-brief
```

Generates CPU workload using one worker for 60 seconds.

## 5.3 CPU stress test with two workers

```bash
stress-ng --cpu 2 --timeout 60s --metrics-brief
```

Generates CPU workload using two workers.

## 5.4 CPU stress test with four workers

```bash
stress-ng --cpu 4 --timeout 60s --metrics-brief
```

Generates CPU workload using four workers.

Compare CPU utilization, temperature and throttling across the tests.

The number of workers should be chosen according to the number of available CPU cores.

## 5.5 Memory stress test

```bash
stress-ng --vm 1 --vm-bytes 50% --timeout 60s --metrics-brief
```

Uses approximately 50% of available memory for the stress test.

Observe:
- Memory utilization.
- Available memory.
- Swap activity.
- System stability.

**Safety:** Run moderate tests initially. Monitor temperature and memory usage, avoid excessive swap activity, and stop the test if the system becomes unstable or overheats. Synthetic stress tests should not be run alongside important production workloads.

---

# 6. Recording and Comparing Results

Create a table to record the results from each workload test.

| Metric | Test 1 | Test 2 | Test 3 | Test 4 |
|---|---|---|---|---|
| Number of cameras | 1 | 2 | 3 | 4 |
| Resolution | 640×480 | 640×480 | 640×480 | 640×480 |
| Input FPS/camera | 10 | 10 | 10 | 10 |
| CPU utilization (%) | | | | |
| RAM utilization (%) | | | | |
| Processing FPS | | | | |
| Average latency (ms) | | | | |
| Dropped frames | | | | |
| Temperature (°C) | | | | |
| Network bandwidth (Mbps) | | | | |

The values should be obtained experimentally rather than estimated.

For fair comparisons:
- Keep the model and its configuration constant.
- Use the same input videos or equivalent camera conditions.
- Maintain consistent environmental conditions.
- Repeat each test several times.
- Record the duration of each test.

---

# 7. Identify the Scalability Limitations

A Raspberry Pi may start showing performance limitations when the workload increases.

Look for the following signs:

| Observation | Possible limitation |
|---|---|
| CPU utilization consistently near 100% | CPU bottleneck |
| Very low available RAM | Memory limitation |
| Increasing swap usage | Memory pressure |
| Decreasing processing FPS | Insufficient processing capacity |
| Increasing processing latency | Processing bottleneck or growing queues |
| Increasing dropped frames | Inadequate processing throughput |
| High operating temperature | Cooling limitation |
| CPU throttling | Thermal or power-related limitation |
| Network congestion | Insufficient network bandwidth |
| Application crashes | Resource exhaustion or software instability |

A CPU reaching 100% utilization does not automatically mean that the application has failed. The important question is whether the application still meets its required performance targets.

---

# 8. Recommended Workload Testing Procedure

The following sequence can be used to assess the scalability of the Raspberry Pi.

### Step 1: Baseline testing

- Connect one camera.
- Run the existing detection application.
- Record CPU, RAM, temperature, FPS and latency.

### Step 2: Resolution testing

- Increase image resolution.
- Keep other parameters constant.
- Observe changes in processing performance.

### Step 3: Frame-rate testing

- Increase the input FPS.
- Maintain the same resolution.
- Record processing FPS, latency and dropped frames.

### Step 4: Concurrent workload testing

- Connect additional cameras or use multiple simultaneous streams.
- Increase the number of processing tasks.
- Monitor resource consumption and application performance.

### Step 5: Sustained workload testing

- Run the application continuously for 30–60 minutes.
- Monitor temperature, CPU utilization, RAM and processing performance.
- Check for throttling, crashes and performance degradation.

### Step 6: Software optimization

Apply optimizations such as:

- Reducing image resolution.
- Reducing input FPS.
- Using lightweight AI/ML models.
- Applying model quantization.
- Avoiding unnecessary data processing.
- Improving memory management.
- Using parallel processing where beneficial.

Repeat the workload tests and compare the results with the original baseline.

---

# 9. Improving Scalability

The scalability of the Raspberry Pi is constrained by its physical hardware, but its effective workload capacity can be improved.

| Approach | Description |
|---|---|
| Software optimization | Improve code efficiency and reduce unnecessary computations. |
| Model optimization | Use lightweight models and quantization. |
| Resolution reduction | Reduce the amount of image data processed. |
| Frame-rate control | Process only the required number of frames. |
| Memory optimization | Reduce unnecessary memory allocation and copying. |
| Parallel processing | Distribute independent tasks across CPU cores. |
| Storage upgrades | Use a compatible SSD for additional capacity and potentially better I/O performance. |
| Network optimization | Use Ethernet where appropriate and avoid unnecessary transmission. |
| Workload distribution | Distribute processing across multiple edge devices. |
| Hardware upgrades | Use a more powerful processor or an appropriate AI accelerator. |

## 10. Vertical and Horizontal Scaling

### 10.1 Vertical scaling (Scaling up)

Improving the resources of an existing device.

Examples:
- Adding compatible external storage.
- Using an external AI accelerator.
- Improving cooling.
- Upgrading to a more powerful Raspberry Pi model.

RAM and CPU upgrades are generally not user-replaceable on Raspberry Pi boards.

### 10.2 Horizontal scaling (Scaling out)

Adding more edge devices to distribute the workload.

Example:

- Raspberry Pi 1: Processes Camera 1.
- Raspberry Pi 2: Processes Camera 2.
- Raspberry Pi 3: Processes Camera 3.
- Central server: Collects and aggregates processed information.

This allows the workload to be distributed instead of overloading a single device.

---

# 11. Final Assessment

The objective of workload testing is to determine how much work the Raspberry Pi can handle while maintaining the required processing speed, accuracy and reliability.

The final assessment should document:

1. Maximum number of camera streams handled.
2. Maximum tested input resolution.
3. Maximum tested input FPS.
4. CPU utilization under different workloads.
5. RAM consumption.
6. Processing FPS.
7. Average and peak latency.
8. Dropped-frame percentage.
9. Operating temperature.
10. Performance under sustained workloads.
11. Performance improvements after software optimization.

**Conclusion:** Scalability is not simply whether the Raspberry Pi can perform a task. It is whether it can continue performing effectively as the workload increases. Workload testing helps identify its practical limits and determine whether software optimization, workload distribution or hardware upgrades are necessary.