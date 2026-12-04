K ?= 0.96
CONDENSE ?= 0.97
EPOCH ?= 1764806400
PREFIX ?= /usr
FONTDIR ?= $(PREFIX)/share/fonts/monego

UV := uv run --frozen --quiet

# upstream/ 是冻结的上游原件（构建输入与校验基准），dist/ 是产物（安装用）
SOURCES := $(sort $(wildcard upstream/*.otf))
TARGETS := $(patsubst upstream/%,dist/%,$(SOURCES))

.DEFAULT_GOAL := all
.PHONY: all check install clean

all: $(TARGETS)

dist/%.otf: upstream/%.otf tools/build.py tools/verify.py pyproject.toml uv.lock
	@mkdir -p $(@D)
	$(UV) python tools/build.py --k $(K) --condense $(CONDENSE) --epoch $(EPOCH) $< $@

# verify.py 断言产物结构；第二条锁住「产物只能由 build.py 生成」
check: all
	$(UV) python tools/verify.py --k $(K) --condense $(CONDENSE) --epoch $(EPOCH) \
		--vendor upstream --out dist
	@tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	for f in $(TARGETS); do \
		$(UV) python tools/build.py --k $(K) --condense $(CONDENSE) --epoch $(EPOCH) \
			upstream/$${f#dist/} "$$tmp/$${f#dist/}" >/dev/null; \
		cmp -s "$$f" "$$tmp/$${f#dist/}" || { echo "重建结果与 $$f 不一致"; exit 1; }; \
	done; \
	echo "幂等: 重建结果与 dist/ 逐字节一致"

install: all
	install -d $(DESTDIR)$(FONTDIR)
	install -m644 $(TARGETS) $(DESTDIR)$(FONTDIR)/
	@if [ -z "$(DESTDIR)" ]; then fc-cache -f $(FONTDIR) >/dev/null 2>&1 || true; fi

clean:
	rm -f $(TARGETS)
