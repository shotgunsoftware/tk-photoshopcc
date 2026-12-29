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
import sys


import sgtk
import sgtk.platform.framework

logger = sgtk.LogManager.get_logger(__name__)

# Selects the UXP plugin (1) or the CEP extension (0). Overrides the engine's
# use_uxp_plugin setting when set.
UXP_SWITCH_ENV_VAR = "SHOTGUN_ADOBE_PHOTOSHOP_UXP"

_TRUE_VALUES = ("1", "true", "yes", "on")
_FALSE_VALUES = ("0", "false", "no", "off")


def uxp_switch_from_env():
    """
    :returns: True or False if SHOTGUN_ADOBE_PHOTOSHOP_UXP is set to a value
        that turns the UXP plugin on or off, otherwise None.
    """
    value = os.environ.get(UXP_SWITCH_ENV_VAR, "").strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    if value:
        logger.warning(
            "Ignoring %s=%r: use 1 or 0.",
            UXP_SWITCH_ENV_VAR,
            os.environ[UXP_SWITCH_ENV_VAR],
        )
    return None


def uxp_enabled(setting=False):
    """
    :param bool setting: The engine's use_uxp_plugin setting.
    :returns: True if the UXP plugin should be used instead of the CEP
        extension: SHOTGUN_ADOBE_PHOTOSHOP_UXP if it's set, otherwise the
        setting.
    """
    from_env = uxp_switch_from_env()
    if from_env is None:
        return bool(setting)
    return from_env


class EngineConfigurationError(sgtk.TankError):
    pass


def bootstrap(engine_name, context, app_path, app_args, **kwargs):
    """
    Interface for older versions of tk-multi-launchapp.

    This is deprecated and now replaced with the ``startup.py`` file
    and ``SoftwareLauncher`` interface.

    Prepares the environment for a tk-photoshopcc bootstrap. This method
    is called directly from the tk-multi-launchapp.

    :param str engine_name: The name of the engine being used -- "tk-photoshopcc"
    :param context: The context to use when bootstrapping.
    :param str app_path: The path to the host application being launched.
    :param str app_args: The arguments to be passed to the host application
                         on launch.

    :returns: The host application path and arguments.
    """
    # get the necessary environment variable for launch
    env = compute_environment()
    # set the environment
    os.environ.update(env)

    # all good to go
    return (app_path, app_args)


def compute_environment():
    """
    Return the env vars needed to launch the photoshop plugin.

    This will generate a dictionary of environment variables
    needed in order to launch the photoshop plugin.

    :returns: dictionary of env var string key/value pairs.
    """
    env = {}

    framework_location = _get_adobe_framework_location()
    if framework_location is None:
        raise EngineConfigurationError(
            "The tk-framework-adobe could not be found in the current environment. Please check the log for more information."
        )

    _ensure_framework_is_installed(framework_location)

    # set the interpreter with which to launch the CC integration
    env["SHOTGUN_ADOBE_PYTHON"] = sys.executable
    env["SHOTGUN_ADOBE_FRAMEWORK_LOCATION"] = framework_location
    env["SHOTGUN_ENGINE"] = "tk-photoshopcc"
    env["PYTHONPATH"] = os.environ["PYTHONPATH"]

    return env


def compute_uxp_environment(context, engine_name):
    """
    Starts the engine for the UXP plugin and returns the env vars Photoshop
    needs to connect to it.

    With CEP, the extension starts the engine from inside Photoshop. A UXP
    plugin can't start processes, so the launcher starts the engine in its own
    Python process, listening on a free port. Photoshop gets the port and a
    token in its environment, which the plugin reads when its panel opens.

    :param context: The context to start the engine in.
    :param str engine_name: The engine's instance name.
    :returns: dictionary of env var string key/value pairs.
    """
    framework_location = _get_adobe_framework_location()
    if framework_location is None:
        raise EngineConfigurationError(
            "The tk-framework-adobe could not be found in the current environment. Please check the log for more information."
        )

    # An older CEP extension left installed would open its panel next to the
    # UXP plugin's. Updating it gets the version that stays inactive.
    try:
        _ensure_framework_is_installed(framework_location, install_if_missing=False)
    except Exception:
        logger.warning(
            "Couldn't update the installed CEP extension. Its panel might "
            "open next to the UXP plugin's.",
            exc_info=True,
        )

    uxp_startup = _load_framework_module(
        framework_location, "tk_framework_adobe_utils.uxp.startup"
    )

    # Until the engine listens, or if it fails, the plugin reads how the engine
    # is doing from the status file. Like the process log, it's per user and
    # replaced at each launch.
    log_folder = sgtk.LogManager().log_folder
    connection_env = uxp_startup.connection_environment(
        status_file=os.path.join(log_folder, "tk-photoshopcc-uxp-status.json")
    )
    serialized_context = context.serialize(use_json=True)

    engine_env = dict(connection_env)
    engine_env.update(
        {
            "TANK_CONTEXT": serialized_context,
            "TANK_ENGINE": engine_name,
            "SHOTGUN_ENGINE": "tk-photoshopcc",
            "SHOTGUN_ADOBE_APPID": "PHSP",
            "PYTHONPATH": os.environ["PYTHONPATH"],
        }
    )
    log_path = os.path.join(log_folder, "tk-photoshopcc-uxp-process.log")
    uxp_startup.start_engine_process(sys.executable, engine_env, log_path, logger)

    # SHOTGUN_ADOBE_FRAMEWORK_LOCATION is left out on purpose: the CEP
    # extension only starts its own engine when it's set.
    env = dict(connection_env)
    env["TANK_CONTEXT"] = serialized_context
    return env


def _load_framework_module(framework_location, dotted_name):
    """
    Loads a module from the framework's python folder by path, for example
    ``tk_framework_adobe_utils.uxp.startup``. It isn't added to sys.modules, so
    each launch uses the configured framework's version. The module must not
    use relative imports.
    """
    parts = dotted_name.split(".")
    path = os.path.join(framework_location, "python", *parts) + ".py"
    spec = importlib.util.spec_from_file_location(
        "tk_photoshopcc_startup_" + "_".join(parts), path
    )
    if spec is None or spec.loader is None:
        raise ImportError("Failed to load %s" % path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def _get_adobe_framework_location():
    """
    This helper method will query the current disc-location for the configured
    tk-framework-adobe.

    This is necessary, as the the framework relies on an environment variable
    to be set by the parent engine and also the CEP panel to be installed.

    TODO: When the following logic was implemented, there was no way of
        accessing the engine's frameworks at launch time. Once this is
        possible, this logic should be replaced.

    Returns (str or None): The tk-framework-adobe disc-location directory path
        configured under the tk-multi-launchapp
    """

    engine = sgtk.platform.current_engine()
    env_name = engine.environment.get("name")

    env = engine.tank.pipeline_configuration.get_environment(env_name)
    engine_desc = env.get_engine_descriptor("tk-photoshopcc")
    if env_name is None:
        logger.warn(
            (
                "The current environment {!r} "
                "is not configured to run the tk-photohopcc "
                "engine. Please add the engine to your env-file: "
                "{!r}"
            ).format(env, env.disk_location)
        )
        return

    framework_name = None
    for req_framework in engine_desc.get_required_frameworks():
        if req_framework.get("name") == "tk-framework-adobe":
            name_parts = [req_framework["name"]]
            if "version" in req_framework:
                name_parts.append(req_framework["version"])
            framework_name = "_".join(name_parts)
            break
    else:
        logger.warn(
            (
                "The engine tk-photoshopcc must have the "
                "tk-framework-adobe configured in order to run"
            )
        )
        return

    desc = env.get_framework_descriptor(framework_name)
    return desc.get_path()


def _ensure_framework_is_installed(framework_location, install_if_missing=True):
    """
    This method calls the frameworks CEP extension installation
    logic.

    :param bool install_if_missing: If False, only update an extension that's
        already installed.
    """

    # TODO: The following import should be replaced with
    # a more a call like import_framework, once one has
    # access to the configured frameworks at engine start.
    bootstrap_python_path = os.path.join(framework_location, "python")

    sys.path.insert(0, bootstrap_python_path)
    import tk_framework_adobe_utils.startup as startup_utils

    sys.path.remove(bootstrap_python_path)

    # installing the CEP extension. The default call stays as it was, so it
    # still works with framework versions without install_if_missing.
    if install_if_missing:
        startup_utils.ensure_extension_up_to_date(logger)
    else:
        startup_utils.ensure_extension_up_to_date(logger, install_if_missing=False)
