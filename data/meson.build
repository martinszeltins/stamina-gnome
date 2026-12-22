conf = configuration_data()
conf.set('APP_ID', app_id)
conf.set('VERSION', meson.project_version())

desktop_file = configure_file(
  input: 'stamina.desktop.in',
  output: app_id + '.desktop',
  configuration: conf,
  install: true,
  install_dir: get_option('datadir') / 'applications',
)

metainfo_file = configure_file(
  input: 'stamina.metainfo.xml.in',
  output: app_id + '.metainfo.xml',
  configuration: conf,
  install: true,
  install_dir: get_option('datadir') / 'metainfo',
)

foreach size : ['32', '128', '256']
  install_data(
    'icons' / 'stamina-' + size + '.png',
    install_dir: get_option('datadir') / 'icons' / 'hicolor' / size + 'x' + size / 'apps',
    rename: app_id + '.png',
  )
endforeach

# Skins, sounds, music, lessons, phrases and layouts, laid out exactly like
# the original installation directory.
install_subdir(
  'assets',
  install_dir: pkgdatadir,
  strip_directory: true,
)

install_subdir(
  'fonts',
  install_dir: pkgdatadir,
)

desktop_utils = find_program('desktop-file-validate', required: false)
if desktop_utils.found()
  test('validate-desktop', desktop_utils, args: [desktop_file])
endif

appstreamcli = find_program('appstreamcli', required: false)
if appstreamcli.found()
  test(
    'validate-metainfo',
    appstreamcli,
    args: ['validate', '--no-net', '--explain', metainfo_file],
  )
endif
