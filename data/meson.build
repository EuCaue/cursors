desktop_file = i18n.merge_file(
        input: 'io.github.eucaue.Cursors.desktop.in',
       output: 'io.github.eucaue.Cursors.desktop',
         type: 'desktop',
       po_dir: '../po',
      install: true,
  install_dir: get_option('datadir') / 'applications'
)

desktop_utils = find_program('desktop-file-validate', required: false)
if desktop_utils.found()
  test('Validate desktop file', desktop_utils, args: [desktop_file])
endif

appstream_file = i18n.merge_file(
        input: 'io.github.eucaue.Cursors.metainfo.xml.in',
       output: 'io.github.eucaue.Cursors.metainfo.xml',
       po_dir: '../po',
      install: true,
  install_dir: get_option('datadir') / 'metainfo'
)

appstreamcli = find_program('appstreamcli', required: false, disabler: true)
test('Validate appstream file', appstreamcli,
     args: ['validate', '--no-net', '--explain', appstream_file])

install_data('../COPYING',
  install_dir: get_option('datadir') / 'licenses' / 'io.github.eucaue.Cursors',
)

subdir('icons')
