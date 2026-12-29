"""Launch the M3 USB camera service: both camera streams and the zenoh router.

Companion of the IC4 camera_service.launch.py, for the same sensor exposed
over USB 3.0 (libuvc/V4L2, MJPG) instead of MIPI. Runs on its own container
(see Dockerfile.usb_camera_service in m3-camera-service):

    ros2 launch usb_camera_driver usb_camera_service.launch.py

The driver publishes on a fixed relative topic (image_raw), so the M3 topics
are set by remapping:
    camera0 -> /mono_down, camera1 -> /rgb_down (+ each with /camera_info)

The zenohd router started here is the one the nodes talk to
(RMW_IMPLEMENTATION=rmw_zenoh_cpp); set zenoh_router:=false when the router
runs elsewhere (e.g. the host) and it is already reachable.

Reported V4L2 format of this sensor: YUYV 4:2:2 at 2064x1552 (2048x1536
active area plus V4L2 padding), 30/15/10/5 fps, uncompressed on USB 3.0
(~190 MB/s at 30 fps). The sink format is YUY2 (GStreamer's name for YUYV).
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

PACKAGE = 'usb_camera_driver'

NUM_CAMERAS = 2

# Per-camera defaults. camera1_enabled is false until the second USB camera's
# /dev/video node is confirmed: enable it with camera1_enabled:=true and its
# own camera_id. The driver publishes on its fixed base topic image_raw, so
# the M3 topic name comes from the remap of topic below.
CAMERA_DEFAULTS = {
    0: {
        'camera_id': '0',
        'topic': '/mono_down',
        'width': '2064',
        'height': '1552',
        'fps': '30',
        'capture_format': 'YUY2',
        'frame_id': 'mono_down',
        'enabled': 'true',
    },
    1: {
        'camera_id': '2',
        'topic': '/rgb_down',
        'width': '2064',
        'height': '1552',
        'fps': '30',
        'capture_format': 'YUY2',
        'frame_id': 'rgb_down',
        'enabled': 'false',
    },
}


def generate_launch_description():
    # Placeholder calibration bundled with the driver; replace at run time
    # with the real calibration for this sensor once available:
    #   camera0_calibration_file:=file:///path/to/ost-imx900-uvc.yaml
    placeholder_calibration = (
        'file://' + get_package_share_directory(PACKAGE) + '/config/camera.yaml')

    launch_args = []
    camera_nodes = []

    for idx in range(NUM_CAMERAS):
        prefix = f'camera{idx}'
        defaults = CAMERA_DEFAULTS[idx]

        launch_args += [
            DeclareLaunchArgument(
                f'{prefix}_enabled', default_value=defaults['enabled'],
                description='Start this camera stream.'),
            DeclareLaunchArgument(
                f'{prefix}_camera_id', default_value=defaults['camera_id'],
                description='/dev/videoN capture node of this camera '
                            '(not the N where the metadata node sits).'),
            DeclareLaunchArgument(
                f'{prefix}_topic', default_value=defaults['topic'],
                description='Image topic (driver base topic is remapped here).'),
            DeclareLaunchArgument(
                f'{prefix}_width', default_value=defaults['width'],
                description='Image width.'),
            DeclareLaunchArgument(
                f'{prefix}_height', default_value=defaults['height'],
                description='Image height.'),
            DeclareLaunchArgument(
                f'{prefix}_fps', default_value=defaults['fps'],
                description='Stream frame rate.'),
            DeclareLaunchArgument(
                f'{prefix}_capture_format', default_value=defaults['capture_format'],
                description='Pixel format negotiated from the camera: '
                            'YUY2 (V4L2 YUYV) or MJPG.'),
            DeclareLaunchArgument(
                f'{prefix}_frame_id', default_value=defaults['frame_id'],
                description='frame_id stamped on the images.'),
            DeclareLaunchArgument(
                f'{prefix}_calibration_file', default_value=placeholder_calibration,
                description='Camera calibration YAML as a file:// URL '
                            '(empty: camera_info manager default).'),
        ]

        camera_nodes.append(Node(
            package=PACKAGE,
            executable='usb_camera_driver_node',
            name=f'{prefix}_node',
            output='screen',
            condition=IfCondition(LaunchConfiguration(f'{prefix}_enabled')),
            remappings=[
                ('image_raw', LaunchConfiguration(f'{prefix}_topic')),
                ('image_raw/camera_info',
                 [LaunchConfiguration(f'{prefix}_topic'), '/camera_info']),
            ],
            parameters=[{
                # Explicit value_type for the string params: without it, the
                # substitution is parsed as YAML before being passed on.
                'frame_id': ParameterValue(
                    LaunchConfiguration(f'{prefix}_frame_id'), value_type=str),
                'camera_calibration_file': ParameterValue(
                    LaunchConfiguration(f'{prefix}_calibration_file'), value_type=str),
                'camera_id': ParameterValue(
                    LaunchConfiguration(f'{prefix}_camera_id'), value_type=int),
                'image_width': ParameterValue(
                    LaunchConfiguration(f'{prefix}_width'), value_type=int),
                'image_height': ParameterValue(
                    LaunchConfiguration(f'{prefix}_height'), value_type=int),
                'fps': ParameterValue(
                    LaunchConfiguration(f'{prefix}_fps'), value_type=int),
                'capture_format': ParameterValue(
                    LaunchConfiguration(f'{prefix}_capture_format'), value_type=str),
            }],
        ))

    zenoh_router = ExecuteProcess(
        cmd=['ros2', 'run', 'rmw_zenoh_cpp', 'rmw_zenohd'],
        output='screen',
        condition=IfCondition(LaunchConfiguration('zenoh_router')),
    )

    launch_args.append(DeclareLaunchArgument(
        'zenoh_router', default_value='true',
        description='Start the rmw_zenohd router next to the nodes.'))

    return LaunchDescription(launch_args + camera_nodes + [zenoh_router])
