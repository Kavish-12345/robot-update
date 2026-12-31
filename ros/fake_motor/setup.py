import os
from glob import glob

from setuptools import find_packages, setup

package_name = 'fake_motor'

setup(
    name=package_name,
    version='1.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        # Install launch files so "ros2 launch fake_motor ..." can find them
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        # Motor profiles: good + deliberately broken ones
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='kavish',
    maintainer_email='kavishsrivastava37@gmail.com',
    description='Simulated wheel motor and controller for the robot-update project',
    license='MIT',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'fake_motor_node = fake_motor.fake_motor_node:main',
            'controller_node = fake_motor.controller_node:main',
        ],
    },
)
