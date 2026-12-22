gresource_conf = configuration_data()
gresource_conf.set('RESOURCE_PATH', resource_path)

gnome.compile_resources(
  'stamina',
  configure_file(
    input: 'stamina.gresource.xml.in',
    output: 'stamina.gresource.xml',
    configuration: gresource_conf,
  ),
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

python_conf = configuration_data()
python_conf.set('PYTHON', python.find_installation('python3').full_path())
python_conf.set('VERSION', meson.project_version())
python_conf.set('APP_ID', app_id)
python_conf.set('RESOURCE_PATH', resource_path)
python_conf.set('PKGDATADIR', pkgdatadir)

configure_file(
  input: 'stamina.in',
  output: 'stamina',
  configuration: python_conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

configure_file(
  input: 'config.py.in',
  output: 'config.py',
  configuration: python_conf,
  install: true,
  install_dir: moduledir,
)

install_data(
  '__init__.py',
  'main.py',
  'session.py',
  'window.py',
  install_dir: moduledir,
)

foreach package : ['audio', 'core', 'dialogs', 'widgets']
  install_subdir(
    package,
    install_dir: moduledir,
    exclude_directories: ['__pycache__'],
    # UI files are compiled into the GResource instead.
    exclude_files: [
      'add_text_dialog.ui', 'book_dialog.ui', 'lessons_dialog.ui', 'progress_dialog.ui',
      'result_dialog.ui', 'settings_dialog.ui', 'users_dialog.ui',
    ],
  )
endforeach
