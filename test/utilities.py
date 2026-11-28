#Copyright (C) 2021 by Jovid Aminov, Diego Ruiz, Guillaume Dupont-Nivet
# Terra Antiqua is a plugin for the software QGis that deals with the reconstruction of paleogeography.
#Full copyright notice in file: terra_antiqua.py

# coding=utf-8
"""Common functionality used by regression tests."""

import importlib.util
import logging
import os
import sys


LOGGER = logging.getLogger('QGIS')
QGIS_APP = None  # Static variable used to hold hand to running QGIS app
CANVAS = None
PARENT = None
IFACE = None
PROCESSING_INITIALIZED = False


def load_plugin_package():
    """Load this source tree under the package name used by QGIS."""
    if 'terra_antiqua' in sys.modules:
        return sys.modules['terra_antiqua']

    plugin_dir = os.path.abspath(os.path.join(
        os.path.dirname(__file__), os.pardir))
    init_file = os.path.join(plugin_dir, '__init__.py')
    spec = importlib.util.spec_from_file_location(
        'terra_antiqua',
        init_file,
        submodule_search_locations=[plugin_dir])
    if spec is None or spec.loader is None:
        raise ImportError('Could not load the Terra Antiqua plugin package.')

    plugin = importlib.util.module_from_spec(spec)
    sys.modules['terra_antiqua'] = plugin
    spec.loader.exec_module(plugin)
    return plugin


def get_qgis_app():
    """ Start one QGIS application to test against.

    :returns: Handle to QGIS app, canvas, iface and parent. If there are any
        errors, they are raised so test setup failures are visible.
    :rtype: (QgsApplication, CANVAS, IFACE, PARENT)

    If QGIS is already running the handle to that app will be returned.
    """

    from qgis.PyQt import QtCore, QtWidgets
    from qgis.core import Qgis, QgsApplication
    from qgis.gui import QgsMapCanvas
    from test.qgis_interface import QgisInterface

    qgis_plugins_path = os.path.join(
        QgsApplication.pkgDataPath(), 'python', 'plugins')
    if os.path.isdir(qgis_plugins_path) and qgis_plugins_path not in sys.path:
        sys.path.insert(0, qgis_plugins_path)

    global QGIS_APP  # pylint: disable=W0603
    global PROCESSING_INITIALIZED  # pylint: disable=W0603

    if QGIS_APP is None:
        gui_flag = True  # All test will run qgis in gui mode
        argv = sys.argv
        version_int = getattr(Qgis, 'QGIS_VERSION_INT', None) or Qgis.versionInt()
        if version_int >= 40000:
            argv = [arg.encode(sys.getfilesystemencoding()) for arg in argv]
        QGIS_APP = QgsApplication(argv, gui_flag)
        QGIS_APP.initQgis()
        s = QGIS_APP.showSettings()
        LOGGER.debug(s)

    if not PROCESSING_INITIALIZED:
        from processing.core.Processing import Processing
        Processing.initialize()
        PROCESSING_INITIALIZED = True

    global PARENT  # pylint: disable=W0603
    if PARENT is None:
        PARENT = QtWidgets.QWidget()

    global CANVAS  # pylint: disable=W0603
    if CANVAS is None:
        CANVAS = QgsMapCanvas(PARENT)
        CANVAS.resize(QtCore.QSize(400, 400))

    global IFACE  # pylint: disable=W0603
    if IFACE is None:
        IFACE = QgisInterface(CANVAS)

    return QGIS_APP, CANVAS, IFACE, PARENT
