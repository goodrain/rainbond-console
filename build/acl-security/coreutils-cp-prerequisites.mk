.PHONY: rainbond-cp-prerequisites
rainbond-cp-prerequisites: $(filter lib/%,$(BUILT_SOURCES)) src/version.c src/version.h
