// Runs a features.h on the laptop. stdin: float32 samples. stdout: float32 feature frames.
#include <cstdio>
#include <vector>
#include FEATURES_H
int main(int argc, char **argv) {
  if (argc != 7) return 2;
  FeatCfg c; c.fs = atoi(argv[1]); c.win = atoi(argv[2]); c.hop = atoi(argv[3]);
  c.nfft = atoi(argv[4]); c.mels = atoi(argv[5]); c.mfcc = atoi(argv[6]);
  FeaturePipeline p; if (!p.begin(c)) return 3;
  std::vector<float> x; float v; while (fread(&v, 4, 1, stdin) == 1) x.push_back(v);
  std::vector<float> out(p.outSize());
  for (size_t s = 0; s + c.win <= x.size(); s += c.hop) {
    p.compute(x.data() + s, out.data()); fwrite(out.data(), 4, out.size(), stdout);
  }
}
