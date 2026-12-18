# Copyright (c) 2019 Shotgun Software Inc.
#
# CONFIDENTIAL AND PROPRIETARY
#
# This work is provided "AS IS" and subject to the Shotgun Pipeline Toolkit
# Source Code License included in this distribution package. See LICENSE.
# By accessing, using, copying or modifying this work you indicate your
# agreement to the Shotgun Pipeline Toolkit Source Code License. All rights
# not expressly granted therein are reserved by Shotgun Software Inc.

import importlib.util
import os
import re
import sys


from sgtk import TankError
from sgtk.platform import SoftwareLauncher, SoftwareVersion, LaunchInformation


class PhotoshopLauncher(SoftwareLauncher):
    """
    Handles the launching of Photoshop. Contains the logic for
    scanning for installed versions of the software and
    how to correctly set up a launch environment for the tk-photoshopcc
    engine.
    """

    # Named regex strings to insert into the executable template paths when
    # matching against supplied versions and products. Similar to the glob
    # strings, these allow us to alter the regex matching for any of the
    # variable components of the path in one place
    COMPONENT_REGEX_LOOKUP = {
        "version": r"[\d.]+",
        "version_back": r"[\d.]+",  # backreference to ensure same version
    }

    # This dictionary defines a list of executable template strings for each
    # of the supported operating systems. The templates are used for both
    # globbing and regex matches by replacing the named format placeholders
    # with an appropriate glob or regex string. As Adobe adds modifies the
    # install path on a given OS for a new release, a new template will need
    # to be added here.
    #
    # For the 2020 release cycle, Adobe changed conventions and removed the
    # "CC" part of the path.
    EXECUTABLE_MATCH_TEMPLATES = [
        {
            # /Applications/Adobe Photoshop 2020/Adobe Photoshop CC 2020.app
            "darwin": "/Applications/Adobe Photoshop {version}/Adobe Photoshop {version_back}.app",
            # C:\program files\Adobe\Adobe Photoshop 2020\Photoshop.exe
            "win32": "C:/Program Files/Adobe/Adobe Photoshop {version}/Photoshop.exe",
        },
        {
            # /Applications/Adobe Photoshop CC 2017/Adobe Photoshop CC 2017.app
            "darwin": "/Applications/Adobe Photoshop CC {version}/Adobe Photoshop CC {version_back}.app",
            # C:\program files\Adobe\Adobe Photoshop CC 2017\Photoshop.exe
            "win32": "C:/Program Files/Adobe/Adobe Photoshop CC {version}/Photoshop.exe",
        },
    ]

    SUPPORTED_PLATFORMS = ["darwin", "win32"]

    # Photoshop versions supported with the CEP extension and the UXP plugin.
    MINIMUM_CEP_VERSION = "2015.5"
    MINIMUM_UXP_VERSION = "2025"

    @property
    def minimum_supported_version(self):
        """
        The minimum software version that is supported by the launcher.
        """
        if self._uxp_enabled():
            return self.MINIMUM_UXP_VERSION
        return self.MINIMUM_CEP_VERSION

    def _load_bootstrap(self):
        """
        Imports python/startup/bootstrap.py, once per launcher.
        """
        if getattr(self, "_bootstrap", None) is not None:
            return self._bootstrap

        # note: all the business logic for how to launch is
        #       located in the python/startup folder to be compatible
        #       with older versions of the launch workflow
        bootstrap_python_path = os.path.join(
            self.disk_location, "python", "startup", "bootstrap.py"
        )

        spec = importlib.util.spec_from_file_location(
            "bootstrap", bootstrap_python_path
        )
        if spec is None or spec.loader is None:
            raise ImportError(
                f"Failed to load the bootstrap module from {bootstrap_python_path}"
            )
        bootstrap = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bootstrap)
        self._bootstrap = bootstrap
        return bootstrap

    def _uxp_enabled(self):
        """
        :returns: True if the UXP plugin should be used:
            SHOTGUN_ADOBE_PHOTOSHOP_UXP if it's set, otherwise the
            use_uxp_plugin setting.
        """
        return self._load_bootstrap().uxp_enabled(
            self.get_setting("use_uxp_plugin", False)
        )

    def _check_uxp_version(self, exec_path):
        """
        Raises if the executable is a Photoshop version older than the UXP
        plugin supports. Executables configured outside the usual install
        folders aren't checked by the software scan, so check the path here.
        """
        match = re.search(r"Photoshop (?:CC )?(\d{4})", exec_path)
        if match and int(match.group(1)) < int(self.MINIMUM_UXP_VERSION):
            raise TankError(
                "Photoshop %s doesn't support the Flow Production Tracking UXP "
                "plugin. Use Photoshop %s or later, or turn off the "
                "use_uxp_plugin setting (or set %s=0) to use the CEP extension."
                % (
                    match.group(1),
                    self.MINIMUM_UXP_VERSION,
                    "SHOTGUN_ADOBE_PHOTOSHOP_UXP",
                )
            )

    def prepare_launch(self, exec_path, args, file_to_open=None):
        """
        Prepares an environment to launch Photoshop so that will automatically
        load Toolkit after startup.

        :param str exec_path: Path to Maya executable to launch.
        :param str args: Command line arguments as strings.
        :param str file_to_open: (optional) Full path name of a file to open on launch.
        :returns: :class:`LaunchInformation` instance
        """

        # find the bootstrap script and import it.
        bootstrap = self._load_bootstrap()

        # determine all environment variables
        if self._uxp_enabled():
            self.logger.debug("Launching Photoshop with the UXP plugin.")
            self._check_uxp_version(exec_path)
            required_env = bootstrap.compute_uxp_environment(
                self.context, self.engine_name
            )
        else:
            required_env = bootstrap.compute_environment()

        # Add std context and site info to the env
        std_env = self.get_standard_plugin_environment()
        required_env.update(std_env)

        if file_to_open:
            # If we have a file to open, add it to the end of the args so Photoshop opens the file.
            # By providing the file as an arg, this will ensure that on Windows, Photoshop will open the file
            # in a pre-existing Photoshop session if one is found.
            args = " ".join([args, file_to_open])

        return LaunchInformation(exec_path, args, required_env)

    def scan_software(self):
        """
        Scan the filesystem for all photoshop executables.

        :return: A list of :class:`SoftwareVersion` objects.
        """

        self.logger.debug("Scanning for Photoshop executables...")

        # use the bundled icon
        icon_path = os.path.join(self.disk_location, "icon_256.png")
        self.logger.debug("Using icon path: %s" % (icon_path,))

        if sys.platform not in self.SUPPORTED_PLATFORMS:
            self.logger.debug("Photoshop not supported on this platform.")
            return []

        all_sw_versions = []

        for match_template_set in self.EXECUTABLE_MATCH_TEMPLATES:
            for executable_path, tokens in self._glob_and_match(
                match_template_set[sys.platform], self.COMPONENT_REGEX_LOOKUP
            ):
                self.logger.debug(
                    "Processing %s with tokens %s", executable_path, tokens
                )
                # extract the components (default to None if not included). but
                # version is in all templates, so should be there.
                executable_version = tokens.get("version")

                sw_version = SoftwareVersion(
                    executable_version, "Photoshop", executable_path, icon_path
                )
                supported, reason = self._is_supported(sw_version)
                if supported:
                    all_sw_versions.append(sw_version)
                else:
                    self.logger.debug(reason)

        return all_sw_versions
