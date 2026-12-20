Name: the-watcher
Version: %{app_version}
Release: 1
Summary: Local Linux terminal monitor for network connections
License: MIT
URL: https://github.com/a1bext/the-watcher
Source0: the-watcher.pyz
Source1: LICENSE
BuildArch: noarch
Requires: python3 >= 3.10
AutoReqProv: no

%description
Inspect local sockets, TCP usage and new peers with masked IPs by default.

%install
install -Dm755 %{SOURCE0} %{buildroot}%{_bindir}/the-watcher
install -Dm644 %{SOURCE1} %{buildroot}%{_datadir}/licenses/the-watcher/LICENSE

%files
%{_bindir}/the-watcher
%license %{_datadir}/licenses/the-watcher/LICENSE
