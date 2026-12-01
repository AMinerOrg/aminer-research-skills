"""Include authoritative root JSON resources in installed wheels."""
from pathlib import Path
import shutil

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildWithResources(build_py):
    def run(self):
        super().run()
        source = Path(__file__).resolve().parent
        target = Path(self.build_lib) / 'ranker' / 'data'
        for directory in ('schemas', 'config'):
            shutil.copytree(source / directory, target / directory, dirs_exist_ok=True)


setup(cmdclass={'build_py': BuildWithResources})
