exports_files([
	"version.bzl",
	"version_gen.bzl",
	"py_wheel_stamped.bzl"])


py_library(
    name = "devlink",
    srcs = ["devlink.py"],
    visibility = ["//visibility:public"],
)

py_test(
    name = "test_devlink",
    srcs = ["test_devlink.py"],
    deps = [":devlink"],
    size = "small",
)
