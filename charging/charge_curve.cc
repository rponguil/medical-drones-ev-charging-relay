// CC-CV charge of a drone battery pack with the equivalent-circuit model and
// charger of gz_ecm_battery_plugin v1.4.0 (BatteryPack.hh). Cell parameters
// and pack layout are read from the arguments so that nothing is hard-coded.
//
// Usage: charge_curve <ocv_csv> <capacity_Ah> <R0> <R1> <tau1_s>
//                     <I_cc_pack_A> <V_lim_pack_V> <I_term_pack_A> <soc0> <dt_s>
//                     <series_cells> <parallel_cells>
// Writes CSV to stdout: t_s,soc,current_pack_A,v_pack_V  (one row per second)
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include "gz_ecm_battery_plugin/BatteryPack.hh"

using namespace gz_ecm_battery_plugin;

int main(int argc, char **argv)
{
  if (argc != 13) { std::fprintf(stderr, "bad arguments\n"); return 2; }
  std::vector<double> xs, ys;
  std::ifstream f(argv[1]);
  std::string line;
  std::getline(f, line);  // header: soc,ocv
  while (std::getline(f, line))
  {
    std::stringstream ss(line); std::string a, b;
    std::getline(ss, a, ','); std::getline(ss, b, ',');
    xs.push_back(std::stod(a)); ys.push_back(std::stod(b));
  }
  CubicSpline ocv; ocv.Build(xs, ys);

  EscModelParams cell;
  cell.capacityAh = std::atof(argv[2]);
  cell.r0 = std::atof(argv[3]);
  cell.r1 = std::atof(argv[4]);
  cell.c1 = std::atof(argv[5]) / cell.r1;   // tau1 = R1 * C1
  cell.coulombicEff = 1.0;

  PackParams pack;
  pack.seriesCells = std::atoi(argv[11]);
  pack.parallelCells = std::atoi(argv[12]);
  pack.chargeCurrent = std::atof(argv[6]);
  pack.chargeVoltageLimit = std::atof(argv[7]);
  pack.chargeTerminationCurrent = std::atof(argv[8]);

  BatteryPack bp;
  bp.Configure(cell, ocv, pack);
  bp.Reset(std::atof(argv[9]));
  const double dt = std::atof(argv[10]);

  std::printf("t_s,soc,current_pack_A,v_pack_V\n");
  double t = 0.0, nextOut = 0.0;
  for (long k = 0; k < 20000000 && !bp.ChargeComplete(); ++k)
  {
    const double v = bp.Step(0.0, true, dt);
    t += dt;
    if (t + 1e-9 >= nextOut)
    {
      std::printf("%.1f,%.6f,%.4f,%.4f\n", t, bp.StateOfCharge(), bp.Current(), v);
      nextOut += 1.0;
    }
  }
  std::printf("%.1f,%.6f,%.4f,%.4f\n", t, bp.StateOfCharge(), bp.Current(), 0.0);
  return 0;
}
