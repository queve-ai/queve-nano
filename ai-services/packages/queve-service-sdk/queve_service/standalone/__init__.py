"""The standalone mode of the SDK (docs/service-development-guide.md): the way to run a service and test it alone,
without queve, against the double of queve (queve_service.double) or a deployed queve.

    pages          the pages of a service alone and its static files
    shell_double   the visual double of the shell of queve around its pages, with fixed example data
    against        the check of the mode «against queve»: alone, with the public API and the models of a deployed queve
    settings       the settings of Django of a service alone (QUEVE_SERVICE=<its app>), and settings_test for its tests
    urls           its addresses

Apart from the SDK proper (queve_service), which runs in queve too: never in a deployment.
"""
