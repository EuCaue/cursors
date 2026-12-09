project(
    'cursors',
    version: '0.1.0',
    meson_version: '>= 1.0.0',
    default_options: ['warning_level=2', 'werror=false'],
)

i18n = import('i18n')
gnome = import('gnome')

dependency('gtk4', version: '>= 4.10.0')
dependency('libadwaita-1', version: '>= 1.5.0')

subdir('data')
subdir('src')
subdir('po')

gnome.post_install(gtk_update_icon_cache: true, update_desktop_database: true)
