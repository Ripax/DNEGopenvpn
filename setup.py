from setuptools import find_packages, setup


setup(
    name="dneg-vpn",
    version="0.1.0",
    description="DNEG VPN system tray application",
    packages=find_packages(),
    py_modules=["openVPN"],
    package_data={"icon": ["*.png"]},
    python_requires=">=3.8",
    install_requires=["PyQt5", "pyotp>=2.9,<3"],
    entry_points={"console_scripts": ["dneg-vpn=openVPN:main"]},
)