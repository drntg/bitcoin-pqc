# Bitcoin-PQC

**Post-quantum cryptography integration for Bitcoin via witness version 2.** A Bitcoin Core fork that adds hybrid Schnorr + post-quantum digital signatures to consensus and validation, developed as a diploma thesis at the Faculty of Informatics, Masaryk University, 2026.

This fork claims **witness version 2** — the same extension mechanism used by SegWit (v0) and Taproot (v1) — and supports four post-quantum signature schemes:

- **Dilithium2** (NIST: ML-DSA-44)
- **Falcon-512** (NIST: FN-DSA-512)
- **MAYO-1**
- **SPHINCS+-SHA2-128f-simple** (NIST: SLH-DSA-SHA2-128f)

Each spend pairs a classical Schnorr signature over the tweaked Taproot key with a PQC signature over the same `sighash`, so the security of an output depends on both primitives at once. Pre-activation nodes treat the new outputs as anyone-can-spend; upgraded nodes enforce the full hybrid validation rules. The integration is wired through the wallet, PSBT signing flow, mempool policy, and consensus validation, with a buried deployment for regtest activation.

## Thesis

|   |   |
|---|---|
| **Title** | Post-Quantum Cryptography in Bitcoin |
| **Author** | David Fíža |
| **Institution** | Masaryk University, Faculty of Informatics |
| **Year** | 2026 |
| **Supervisor** | Mgr. Marek Sýs, Ph.D. |
| **Thesis snapshot** | commit [`bfcb72f1`](https://github.com/drntg/bitcoin-pqc/commit/bfcb72f106ba2c63d76be173a4c860c5a0bf8beb) |

## Building

This fork follows the standard Bitcoin Core build process and additionally depends on **[liboqs 0.12.0](https://github.com/open-quantum-safe/liboqs/releases/tag/0.12.0)** for PQC primitives. Install liboqs first:

```bash
git clone --branch 0.12.0 https://github.com/open-quantum-safe/liboqs
cd liboqs
cmake -B build -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON
cmake --build build --parallel
sudo cmake --install build
```

Then build Bitcoin-PQC:

```bash
cmake -B build -DBUILD_BENCH=ON -DENABLE_WALLET=ON -DBUILD_GUI=OFF
cmake --build build --parallel
```

See [`doc/build-unix.md`](doc/build-unix.md) for full Bitcoin Core build instructions.

## Benchmarks

The benchmark pipeline lives in [`contrib/pqc-bench/`](contrib/pqc-bench/). To reproduce the thesis numbers:

```bash
RUN_PROFILE=full REPEATS=10 ./contrib/pqc-bench/run_all.sh
```

The aggregated run referenced in the thesis is in [`bench-results/20260329T165120Z/`](bench-results/20260329T165120Z/).

## License

Bitcoin Core is released under the MIT license (see [COPYING](COPYING)). The post-quantum cryptography additions in this fork follow the same license.

---

# Original Bitcoin Core README

Bitcoin Core integration/staging tree
=====================================

https://bitcoincore.org

For an immediately usable, binary version of the Bitcoin Core software, see
https://bitcoincore.org/en/download/.

What is Bitcoin Core?
---------------------

Bitcoin Core connects to the Bitcoin peer-to-peer network to download and fully
validate blocks and transactions. It also includes a wallet and graphical user
interface, which can be optionally built.

Further information about Bitcoin Core is available in the [doc folder](/doc).

License
-------

Bitcoin Core is released under the terms of the MIT license. See [COPYING](COPYING) for more
information or see https://opensource.org/license/MIT.

Development Process
-------------------

The `master` branch is regularly built (see `doc/build-*.md` for instructions) and tested, but it is not guaranteed to be
completely stable. [Tags](https://github.com/bitcoin/bitcoin/tags) are created
regularly from release branches to indicate new official, stable release versions of Bitcoin Core.

The https://github.com/bitcoin-core/gui repository is used exclusively for the
development of the GUI. Its master branch is identical in all monotree
repositories. Release branches and tags do not exist, so please do not fork
that repository unless it is for development reasons.

The contribution workflow is described in [CONTRIBUTING.md](CONTRIBUTING.md)
and useful hints for developers can be found in [doc/developer-notes.md](doc/developer-notes.md).

Testing
-------

Testing and code review is the bottleneck for development; we get more pull
requests than we can review and test on short notice. Please be patient and help out by testing
other people's pull requests, and remember this is a security-critical project where any mistake might cost people
lots of money.

### Automated Testing

Developers are strongly encouraged to write [unit tests](src/test/README.md) for new code, and to
submit new unit tests for old code. Unit tests can be compiled and run
(assuming they weren't disabled during the generation of the build system) with: `ctest`. Further details on running
and extending unit tests can be found in [/src/test/README.md](/src/test/README.md).

There are also [regression and integration tests](/test), written
in Python.
These tests can be run (if the [test dependencies](/test) are installed) with: `build/test/functional/test_runner.py`
(assuming `build` is your build directory).

The CI (Continuous Integration) systems make sure that every pull request is tested on Windows, Linux, and macOS.
The CI must pass on all commits before merge to avoid unrelated CI failures on new pull requests.

### Manual Quality Assurance (QA) Testing

Changes should be tested by somebody other than the developer who wrote the
code. This is especially important for large or high-risk changes. It is useful
to add a test plan to the pull request description if testing the changes is
not straightforward.

Translations
------------

Changes to translations as well as new translations can be submitted to
[Bitcoin Core's Transifex page](https://explore.transifex.com/bitcoin/bitcoin/).

Translations are periodically pulled from Transifex and merged into the git repository. See the
[translation process](doc/translation_process.md) for details on how this works.

**Important**: We do not accept translation changes as GitHub pull requests because the next
pull from Transifex would automatically overwrite them again.
