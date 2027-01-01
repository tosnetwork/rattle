# O3 paired measurements for #110

Copyright 2026 TOS Network

Linux 6.8.0-149-generic x86-64 on a shared Intel Xeon Platinum 8455C, CPU 7 for the child and CPU 6 for the RSS observer. The seed, revisions and commands are in [the replay instructions](README.md). The SHA-256 of the original JSON lines is `4ebeac266e8e0604127b4f5d1155ad277de0548cc875f88323540345015a7c5b`.

All five changes preserved the bank image and output. The 24-program corpus retained 2,607 compiled functions, 49 declines, 1,632,628 code bytes and checksum f818ff8cb56ef126. These controls show no broad compilation speedup. The largest time differences are concentrated in particular input shapes.

- **Spill assignment.** With 65,536 occupants and one exception, every assigned slot matched the reference. The candidate also took longer at 96 and 2,047 occupants, below the 2,048 threshold. Do not extrapolate the large-queue result to small queues.
- **Switches.** The 131,072-key image with a default shrank from 1,744,964 to 83 bytes. The independent caller checked 131,072 defined keys and 524,288 out-of-domain keys for each such function. Cases below the recognition threshold include small slowdowns.
- **Layout and loads.** Large strictly increasing tag sets and adjacent rows benefited most. Four tags and the shortest load row were slower in this run. Short input results are sensitive to process startup and code placement.
- **Emission.** The 8,206-item image remained 65,534 bytes and the median sampled RSS changed by only 2 KiB. At 65,536 items, an image of 524,174 bytes occupies 128 pages of 4 KiB even though the scratch reservation is larger. The peak estimates vary in both directions across branch shapes. These measurements do not support a general claim of lower peak RSS.

## All cases

The table gives median milliseconds, median paired time ratio, wins in eight pairs, median sampled peak KiB and count of usable memory pairs. One pair for the shortest emission case lacked a reading and was discarded from the memory comparison only. The 24 and bank rows are repeated independently for each change. Load keys encode length, initial offset and perturbation (0 unchanged, 1 width, 2 base, 3 index, 4 displacement). Switch keys encode the number of varying bits and whether the default is undefined (1) or explicit (0).

```text
change case before_ms after_ms ratio wins before_KiB after_KiB rss_pairs
emit bank 1981.1911 1978.9233 1.0002 5 165828.0 165938.0 4
emit 24 1915.6805 1909.1779 1.0034 7 58808.0 57968.0 4
emit function 8.7787 8.7239 1.0044 5 11440.0 10896.0 4
emit regular 2.3698 1.44 1.6025 6 1746.0 1744.0 4
emit routine 8.6464 8.5485 1.0085 7 11390.0 11162.0 4
emit small 0.4431 0.4309 1.0128 5 504 508 3
emit trap 8.691 8.6412 0.998 4 11030.0 11848.0 4
expand bank 2010.6048 2013.2779 0.9973 1 165878.0 165752.0 4
expand 24 1915.9613 1907.9801 1.0039 8 58806.0 58814.0 4
expand 11-0 88.9474 7.364 12.0971 8 8766.0 4326.0 4
expand 11-1 33.7067 7.0476 4.7831 8 5566.0 4324.0 4
expand 17-0 395.9997 28.1313 14.0855 8 303426.0 12344.0 4
expand 17-1 136.7756 28.0211 4.9011 8 87290.0 12422.0 4
expand 3-0 28.6866 28.8214 0.9996 4 4056.0 4128.0 4
expand 3-1 19.8316 19.8718 0.9969 3 4216.0 4222.0 4
expand 8-0 51.4501 52.4997 0.9803 1 4624.0 4694.0 4
expand 8-1 20.1571 20.6717 0.9767 2 4254.0 4328.0 4
expand 9-0 97.1784 8.9603 10.7956 8 5188.0 4190.0 4
expand 9-1 32.6967 8.6446 3.7862 8 4400.0 4194.0 4
layout bank 1980.1112 1984.4198 0.9977 1 166064.0 166004.0 4
layout 24 1907.9586 1908.079 0.9998 3 58804.0 58812.0 4
layout errno 118.7778 21.1606 5.6161 8 536.0 536.0 4
layout ether 102.0296 24.4183 4.1849 8 528.0 532.0 4
layout keys 195.047 8.5313 22.8377 8 622.0 628.0 4
layout protocol 237.8449 2.8405 83.6453 8 930.0 934.0 4
layout small 71.9961 72.8288 0.986 0 494.0 502.0 4
loads bank 2000.8177 1989.8086 1.0066 6 165992.0 165986.0 4
loads 24 1921.3746 1918.3933 1.0041 6 58804.0 58808.0 4
loads 1-0-0 39.7848 42.5382 0.9537 2 3108.0 3106.0 4
loads 128-1-0 177.0062 143.0928 1.2522 8 6386.0 6386.0 4
loads 31-1-0 20.4071 16.23 1.2529 8 3368.0 3368.0 4
loads 32-1-0 28.163 19.1747 1.4599 8 3392.0 3392.0 4
loads 4-1-0 86.5033 84.507 1.0143 5 3124.0 3124.0 4
loads 63-1-0 76.566 43.8032 1.7602 8 4020.0 4022.0 4
loads 64-0-0 41.1981 42.5177 0.9808 1 4044.0 4042.0 4
loads 64-1-0 116.4504 50.194 2.3046 8 4086.0 4082.0 4
loads 64-1-1 56.3395 44.7965 1.2823 8 4070.0 4064.0 4
loads 64-1-2 64.0242 47.4907 1.3279 8 4086.0 4086.0 4
loads 64-1-3 61.6012 47.3248 1.2927 8 4080.0 4078.0 4
loads 64-1-4 60.5106 46.1214 1.3226 8 4084.0 4080.0 4
loads 64-2-0 105.9197 44.5956 2.4017 8 4088.0 4086.0 4
loads 64-3-0 104.9245 44.397 2.3747 8 4082.0 4084.0 4
loads 65-1-0 70.3562 39.3564 1.7882 8 4068.0 4068.0 4
loads 66-1-0 72.2449 40.626 1.7962 8 4092.0 4096.0 4
loads 8-2-0 129.758 125.3162 1.0361 8 3140.0 3140.0 4
spill bank 2006.7681 2013.5666 0.9958 3 165812.0 165934.0 4
spill 24 1914.0541 1907.3328 1.0034 8 58806.0 58768.0 4
spill 2047 17.5552 19.6072 0.9009 1 512.0 528.0 4
spill 2048 17.7066 1.8842 9.4786 8 512.0 530.0 4
spill 65536 622.5243 3.8241 161.9061 8 6266.0 6282.0 4
spill 8192 52.9589 1.8323 28.7172 8 1060.0 1080.0 4
spill 96 7.413 8.1642 0.9176 2 328.0 342.0 4
spill two-files 23.1986 2.2691 10.0061 8 696.0 714.0 4
```
