"""The installer, which has no service."""

from nano.part import Command, Part

from nano_install import init

PART = Part(
    commands={"init": Command("create or complete the configuration", init.add_arguments, init.run)}
)
