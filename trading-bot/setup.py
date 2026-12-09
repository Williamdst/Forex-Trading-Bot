from setuptools import setup

setup(
    name="trader",
    version="0.1.0",
    install_requires=[
        "requests",
        "pydantic",
    ],
    packages=[],   # install only the dependencies, not your repo's code
)