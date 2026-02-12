from setuptools import setup, find_packages

setup(
    name="pocketflow-enhanced",
    version="1.0.0",
    packages=find_packages(),
    python_requires=">=3.9",
    extras_require={
        "dev": ["pytest", "pytest-asyncio"],
    },
    author="Rlin1027",
    description="PocketFlow Enhanced: Visualization, Tracing & Caching extensions for the 100-line LLM framework",
    url="https://github.com/Rlin1027/pocketflow-enhanced",
    license="MIT",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Topic :: Software Development :: Libraries :: Application Frameworks",
    ],
)