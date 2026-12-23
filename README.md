# Toolkit Engine for Adobe Photoshop

![Supported Photoshop versions: 2023 (v24) - 2026 (v27)](https://img.shields.io/badge/Photoshop-2023_%28v24%29_--_2026_%28v27%29-blue "Supported Photoshop versions")
[![Supported VFX Platform: CY2022 - CY2026](https://img.shields.io/badge/VFX_Reference_Platform-CY2022_|_CY2023_|_CY2024_|_CY2025_|_CY2026-blue)](http://www.vfxplatform.com/ "Supported VFX Reference Platform versions")
[![Supported Python versions: 3.9, 3.10, 3.11, 3.13](https://img.shields.io/badge/Python-3.9_|_3.10_|_3.11_|_3.13-blue?logo=python&logoColor=f5f5f5)](https://www.python.org/ "Supported Python versions")

[![Build Status](https://dev.azure.com/shotgun-ecosystem/Toolkit/_apis/build/status/Engines/tk-photoshopcc?branchName=master)](https://dev.azure.com/shotgun-ecosystem/Toolkit/_build/latest?definitionId=69&branchName=master)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

## Documentation
This repository is a part of the Flow Production Tracking Toolkit.

- For more information about this app and for release notes, *see the wiki section*.
- For general information and documentation, click here: https://help.autodesk.com/view/SGDEV/ENU/?contextId=SA_INTEGRATIONS_USER_GUIDE
- For information about Flow Production Tracking in general, click here: https://help.autodesk.com/view/SGSUB/ENU/

## Using this app in your Setup
All the apps that are part of our standard app suite are pushed to our App Store.
This is where you typically go if you want to install an app into a project you are
working on. For an overview of all the Apps and Engines in the Toolkit App Store,
click here: https://help.autodesk.com/view/SGDEV/ENU/?contextId=PC_TOOLKIT_APPS

## UXP plugin (work in progress)

**Don't use this in production.** The engine is moving from Adobe's CEP
extension to a UXP plugin. Until that work is finished, the CEP extension stays
the default and the UXP plugin only connects to the engine.

To try it, launch Photoshop 2025 or later with either of these:

- The engine setting `use_uxp_plugin: true`.
- The environment variable `SHOTGUN_ADOBE_PHOTOSHOP_UXP=1` in the environment
  that starts the Flow Production Tracking desktop app. When it's set, it
  overrides the setting: `1` turns the UXP plugin on, `0` turns it off.

The plugin itself is in tk-framework-adobe, in `uxp/`.

### Customized `context_fields_display` hooks

The UXP plugin shows the hook's HTML as the CEP panel does, with one
difference: UXP never runs inline event handlers. Links made with the engine's
`get_panel_link`, and plain `<a href="https://...">` links, still open in the
browser. Any other `onclick`, or other inline handler, does nothing, and the
plugin logs a warning naming it.

## Have a Question?
Don't hesitate to contact us! You can find us on https://www.autodesk.com/support
