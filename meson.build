project(
  'stamina',
  version: '0.1.0',
  meson_version: '>= 1.1.0',
  default_options: ['warning_level=2', 'werror=false'],
)

gnome = import('gnome')
python = import('python')

app_id = get_option('app_id')
resource_path = '/' + app_id.replace('.', '/')

pkgdatadir = get_option('prefix') / get_option('datadir') / meson.project_name()
moduledir = pkgdatadir / 'stamina'

subdir('data')
subdir('src')

gnome.post_install(
  gtk_update_icon_cache: true,
  update_desktop_database: true,
)
