if(FETCHCONTENT_SOURCE_DIR_LZHL)
    # Direct FetchContent_Populate does not consume source overrides or honor
    # FULLY_DISCONNECTED. Select the reviewed local sources before calling it.
    get_filename_component(LZHL_DIR "${FETCHCONTENT_SOURCE_DIR_LZHL}" ABSOLUTE)
elseif(FETCHCONTENT_FULLY_DISCONNECTED)
    message(FATAL_ERROR "Offline LZHL requires an explicit existing FETCHCONTENT_SOURCE_DIR_LZHL")
else()
    set(LZHL_DIR ${CMAKE_CURRENT_BINARY_DIR}/_deps/lzhl-src/CompLibHeader)
    FetchContent_Populate(lzhl DOWNLOAD_EXTRACT_TIMESTAMP
        GIT_REPOSITORY https://github.com/TheSuperHackers/lzhl-1.0
        GIT_TAG        dfd96e2ca64adaddb35dd4ebadd6add7d5586783
        SOURCE_DIR     ${LZHL_DIR}
    )
endif()

foreach(_lzhl_file _huff.h _lz.h _lzhl.h Huff.cpp Lz.cpp Lzhl.cpp lzhl.h)
    if(NOT EXISTS "${LZHL_DIR}/${_lzhl_file}")
        message(FATAL_ERROR "Incomplete local LZHL source: ${LZHL_DIR}/${_lzhl_file}")
    endif()
endforeach()

add_library(liblzhl STATIC)

target_sources(liblzhl PRIVATE
    "${LZHL_DIR}/_huff.h"
    "${LZHL_DIR}/_lz.h"
    "${LZHL_DIR}/_lzhl.h"
    "${LZHL_DIR}/Huff.cpp"
    "${LZHL_DIR}/Lz.cpp"
    #"${LZHL_DIR}/Lzhl_tcp.cpp"
    #"${LZHL_DIR}/Lzhl_tcp.h"
    "${LZHL_DIR}/Lzhl.cpp"
    "${LZHL_DIR}/lzhl.h"
)

target_include_directories(liblzhl PUBLIC ${LZHL_DIR} ${LZHL_DIR}/..)
