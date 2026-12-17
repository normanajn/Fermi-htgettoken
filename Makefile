VERSION := $(shell sed -n 's/^Version: //p' htgettoken.spec)

# Man-page sources live in man/ ; their HTML renderings are kept in docs/ .
MANNAMES := htgettoken htgettoken-doctor htdestroytoken htdecodetoken httokensh
MANPAGES := $(addprefix man/,$(addsuffix .1,$(MANNAMES)))
HTMLPAGES := $(addprefix docs/,$(addsuffix .html,$(MANNAMES)))

man: $(HTMLPAGES)

docs/%.html : man/%.1
	groff -mandoc -Thtml $< >$@

# Printable quick reference sheet.  Needs Chrome or Chromium, e.g.
#   make quickref CHROME=chromium
ifeq ($(shell uname -s),Darwin)
CHROME ?= /Applications/Google Chrome.app/Contents/MacOS/Google Chrome
else
CHROME ?= google-chrome
endif
quickref: docs/QuickReference.pdf

docs/QuickReference.pdf: docs/QuickReference.html
	"$(CHROME)" --headless --disable-gpu --no-pdf-header-footer \
		--print-to-pdf="$@" "file://$(CURDIR)/$<"

# Populate man/man1/ so the pages can be read in place with
#   MANPATH="$(PWD)/man:$$MANPATH" man htgettoken
# (man looks for man1/ under each MANPATH entry, so point it at man/).
# Also creates the httokendecode alias for htdecodetoken, matching the rpm.
man1: $(MANPAGES)
	mkdir -p man/man1
	cp $(MANPAGES) man/man1/
	cp man/htdecodetoken.1 man/man1/httokendecode.1

cleanman:
	rm -rf man/man1

# Source tarball for koji / rpmbuild, portable across GNU and BSD tar.
# Built from the committed HEAD so the archive is reproducible and clean
# (no venv, build, or dist artifacts); commit or tag before running.
sources:
	git archive --format=tar.gz --prefix=htgettoken-$(VERSION)/ \
		-o htgettoken-$(VERSION).tar.gz HEAD

# Build the PEP 517 sdist and wheel into dist/ for PyPI uploads.
dist:
	python -m build

clean: cleanman
	rm -rf dist build src/*.egg-info htgettoken-*.tar.gz

.PHONY: man quickref man1 cleanman sources dist clean
