%global appid io.github.eucaue.cursors

Name:           cursors
Version:        0.2.1
Release:        1%{?dist}
Summary:        View installed cursor themes
License:        GPL-3.0-or-later
URL:            https://github.com/eucaue/cursors
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  meson
BuildRequires:  gettext
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
BuildRequires:  python3-devel
BuildRequires:  gtk4-devel >= 4.12.0
BuildRequires:  libadwaita-devel >= 1.5.0
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gobject-introspection
Requires:       gtk4 >= 4.12.0
Requires:       libadwaita >= 1.5.0
Requires:       librsvg2

%description
See every cursor of every installed theme, at every size, with animations
and the exact click point. A test area turns the real pointer into the
theme's cursors.

%prep
%autosetup

%build
%meson
%meson_build

%install
%meson_install
%py3_shebang_fix %{buildroot}%{_bindir}/cursors
%find_lang %{name}

%check
%meson_test

%files -f %{name}.lang
%license COPYING
%doc README.md
%{_bindir}/cursors
%{_datadir}/%{name}/
%{_datadir}/applications/%{appid}.desktop
%{_metainfodir}/%{appid}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{appid}.svg
%{_datadir}/icons/hicolor/symbolic/apps/%{appid}-symbolic.svg

%changelog
* Tue Dec 29 2026 caue <souzacaue@proton.me> - 0.2.1-1
- Support LibAdwaita 1.5 for Ubuntu 24.04 and Debian 13
- Add fallbacks for newer Adwaita widgets and fix the narrow theme layout
- Require gobject-introspection in the RPM

* Fri Dec 25 2026 caue <souzacaue@proton.me> - 0.2.0-1
- Apply themes, favorites, history, fuzzy search and theme page preferences.

* Wed Dec 09 2026 caue <souzacaue@proton.me> - 0.1.0-1
- First release
