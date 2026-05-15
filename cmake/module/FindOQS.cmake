# Locate liboqs headers and library.
#
# Result variables:
#   OQS_FOUND
#   OQS_INCLUDE_DIR
#   OQS_LIBRARY
#
# Imported target:
#   OQS::oqs

find_path(OQS_INCLUDE_DIR
  NAMES oqs/oqs.h
)

find_library(OQS_LIBRARY
  NAMES oqs liboqs
)

include(FindPackageHandleStandardArgs)
find_package_handle_standard_args(OQS
  REQUIRED_VARS OQS_INCLUDE_DIR OQS_LIBRARY
)

if(OQS_FOUND AND NOT TARGET OQS::oqs)
  add_library(OQS::oqs UNKNOWN IMPORTED)
  set_target_properties(OQS::oqs PROPERTIES
    IMPORTED_LOCATION "${OQS_LIBRARY}"
    INTERFACE_INCLUDE_DIRECTORIES "${OQS_INCLUDE_DIR}"
  )
endif()

mark_as_advanced(OQS_INCLUDE_DIR OQS_LIBRARY)
