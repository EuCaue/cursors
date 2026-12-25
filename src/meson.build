pkgdatadir = get_option('prefix') / get_option('datadir') / meson.project_name()
moduledir = pkgdatadir / 'cursors'

gnome.compile_resources(
    'cursors',
    'cursors.gresource.xml',
    gresource_bundle: true,
    install: true,
    install_dir: pkgdatadir,
)

python = import('python')

conf = configuration_data()
conf.set('PYTHON', python.find_installation('python3').full_path())
conf.set('VERSION', meson.project_version())
conf.set('localedir', get_option('prefix') / get_option('localedir'))
conf.set('pkgdatadir', pkgdatadir)

configure_file(
    input: 'cursors.in',
    output: 'cursors',
    configuration: conf,
    install: true,
    install_dir: get_option('bindir'),
    install_mode: 'rwxr-xr-x',
)

install_data(
    [
        '__init__.py',
        'apply_theme.py',
        'current_theme.py',
        'cursor_cell.py',
        'favorites.py',
        'history.py',
        'history_dialog.py',
        'main.py',
        'names.py',
        'onboarding.py',
        'preferences.py',
        'scalable.py',
        'storage.py',
        'test_scene.py',
        'theme_page.py',
        'themes.py',
        'welcome.py',
        'window.py',
        'xcursor.py',
    ],
    install_dir: moduledir,
)
