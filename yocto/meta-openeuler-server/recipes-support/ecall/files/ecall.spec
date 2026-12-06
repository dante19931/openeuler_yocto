Name: ecall
Version: %{ecall_version}
Release: 1.oe2403sp4
Summary: openEuler easy_shell debug client
License: GPL-2.0-only
Source0: ecall
AutoReqProv: no

%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none

%description
Userspace client for the openEuler easy_shell debug driver.

%install
install -D -m 0755 %{SOURCE0} %{buildroot}%{_bindir}/ecall

%files
%{_bindir}/ecall
