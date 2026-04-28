from setuptools import setup, find_packages

setup(
    name="crush-exporter",
    version="0.1.0",
    description="Export Crush CLI conversations to Markdown, JSON, or HTML",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    author="Collin Pfeifer",
    url="https://github.com/collinpfeifer/crush-exporter",
    packages=find_packages(),
    install_requires=[],
    entry_points={
        "console_scripts": [
            "crush-export=crush_exporter.cli:main",
        ],
    },
    python_requires=">=3.8",
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
)
