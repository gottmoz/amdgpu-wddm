# SUP-018 Zink and hosted RADV reproduction

Offline results, 1 December 2026.

- Zink source 64c082d37c48de149cd90a1e9e308ee3250ee26f and recipe 472904a4e48b786311723328b90d81a0f9ba4f1e. Plan and four isolated builds on D: exited 0.
- Hosted RADV source e52641e85239bbab28995c7e182366f48148ff51 and recipe 47c4695ae96f39afc3c2ecd7755cb48223b0a29d. The second build exited 0 after 852 Ninja steps.
- Zink used clang-cl and LLD 23.1.4, Meson 1.12.0, Ninja 1.12.1 and SDK/WDK include version 10.0.26100.0. Receipts record tool and header hashes. Zlib source and patch hashes match zlib.wrap.
- All Zink builds used release and isa variants, b_vscrt=mt and default_library=static. Each compile database had 51 selected UMD and Zink units in the paired build/source directories. The selected commands used /MT, x86-64-v3, znver2 and /Brepro. All six DLL version-resource checks passed.
- UMD contract, surface control and UMD analysis passed with the exact Zink release source/build pair. The WDK DDI table and static KMD PE gates passed. The startup mock passed 557 checks and all three negative controls returned exit 1.
- The rebuild-check command exited 0 under the unverified-row policy. It reported zero manifest matches and both Zink pairs as nondeterministic.

## PE comparison

Each pair has identical section layout, executable code, imports, exports and version resources. Differences are confined to the COFF timestamp and the timestamps and CodeView GUID in .rdata. No bytes outside these fields differ.

The release Zink PDBs contain different isolated source roots with matching checksums for Device.cpp and zink_context.c. LLD hashes PDB contents into the GUID and uses a PE content hash for timestamp fields under /Brepro. A minimal source debug-remapping control still differed. [Pinned PDB writer](https://github.com/llvm/llvm-project/blob/7a941dfb2877a0b8cf30323fefa85ad019e0b0f5/llvm/lib/DebugInfo/PDB/Native/PDBFileBuilder.cpp#L341-L360) [Pinned COFF writer](https://github.com/llvm/llvm-project/blob/7a941dfb2877a0b8cf30323fefa85ad019e0b0f5/lld/COFF/Writer.cpp#L2480-L2524)

The original manifest artifact paths were absent. No same-size candidates were found in project scratch. The 2,560-byte Zink size differences and the 1,536-byte RADV difference against the historical manifest remain unexplained. No development replacement was admitted and no complete RC5 package was produced. The official manifest and existing artifacts were preserved.

## SHA-256 receipts

- payload/desktop/bc250d3d_zink.dll (release)
  - Local size 12075520, manifest size 12078080, 20 local byte differences.
  - First bef18355265c9898c7158c684ab4c318aef06cdfd64e8b9ba2e3a499133b55c9
  - Second d1e8c697fcb124a11240a15cb946e5ba8fd3ca2b62b26324e4573e582966800f
  - Manifest DA666364E76363E8086089F3B983C08FE9E479A57E06F68FFCABA59C188B6084
- payload/desktop/bc250d3d_zink.dll (lab)
  - Local size 13635584, manifest size 13638144, 20 local byte differences.
  - First af8e60c9568216b64ec2c5a6a8126acc90512018813a24dc8dd4c2601ba1303f
  - Second 050904d42842e766bb4880425b20c90de1bf60a2eb3d1a3475e599ef2dfa9591
  - Manifest 75BD2DF05D0F741C4DC3226D20572567A300F49D44AB157B23A62D8F56DF541B
- payload/d3d11/amdgpu_wddm_radv.dll (release)
  - Local size 19027968, manifest size 19029504, 20 local byte differences.
  - First 063a6b88e52f1cb5bf9585cc751f707b6e1b81e0a7363b5a4ce4495f8eda4856
  - Second 7a1e3158374a56335eb8103dc9de9830f7e6dc80ce08dae735ca18474fd7bc19
  - Manifest 7BC8D716402EF4BD779DD550F88BF8788D6CBCE1B121BD7FF373ABF4DC4FA08F

## Disk preflight

- C: 9181216768 free bytes. D: 817359233024 free bytes.
- The D: temporary-file write/read probe passed. Recipe scratch and Strata runtime databases and logs are on D:. No compiler cache was observed in use.
