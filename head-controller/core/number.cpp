#include "number.hpp"

namespace head {
namespace {
constexpr int kLastId = 252;
constexpr uint32_t kAnswer = 10;   // ms. A ping and its answer take 5 at the slower speed, a position 8
constexpr uint32_t kSettle = 50;   // ms, GUESS: for the servo to remember a new ID or speed
constexpr int kAlone = 10, kTries = 3;
constexpr dxl::Reg kId{7, 1}, kSpeed{8, 1};
constexpr int32_t kSpeedCode = 2;  // 115,200 (maker)
}  // namespace

void Number::start(uint8_t want) {
  *this = Number();
  want_ = want;
}

size_t Number::tick(uint32_t now, const uint8_t* bytes, size_t n, uint8_t* out) {
  using namespace dxl;
  if (ended_) return 0;
  Answer a;
  heard_ += n;
  for (size_t i = 0; i < n; i++) {
    if (!reader_.push(bytes[i], a) || !waiting_ || a.id != id_) continue;
    waiting_ = false;
    answered(a);
  }
  // A changed ID or speed: the answer may come from the old or the new, so don't listen for one.
  const bool changing = step_ == Step::SetId || step_ == Step::SetSpeed;
  if (waiting_ && now - asked_at_ >= (changing ? kSettle : kAnswer)) {
    waiting_ = false;
    silent();
  }
  if (waiting_ || ended_) return 0;

  waiting_ = true;
  asked_at_ = now;
  reader_.clear();
  echoes_before_ = reader_.echoes;
  heard_ = 0;
  return said_ = ask(out);
}

size_t Number::ask(uint8_t* out) const {
  using namespace dxl;
  const uint8_t id = static_cast<uint8_t>(id_);
  switch (step_) {
    case Step::Scan:
    case Step::FindId:
    case Step::FindSpeed: return ping(out, id);
    case Step::Alone: return read(out, id, reg::kPresent);
    case Step::TorqueOff: return write(out, id, reg::kTorque, 0);
    case Step::IsLimp: return read(out, id, reg::kTorque);
    case Step::SetId: return write(out, id, kId, want_);
    case Step::SetSpeed: return write(out, id, kSpeed, kSpeedCode);
  }
  return 0;
}

// Nothing heard but our own words, if those. Two servos answering out of step can damage a message so badly
// that the reader sees none at all.
bool Number::quiet() const { return heard_ == 0 || (heard_ == said_ && reader_.echoes != echoes_before_); }

void Number::after_limp() {
  if (id_ != want_) next(Step::SetId);
  else if (baud_ != kBaud) next(Step::SetSpeed);
  else ended_ = "ok";
}

void Number::again(Step s, const char* why) {
  if (++tries_ >= kTries) ended_ = why;
  else step_ = s;
}

void Number::answered(const dxl::Answer& a) {
  switch (step_) {
    case Step::Scan:
      if (found >= 0) { ended_ = "several"; return; }
      if (a.value(0, 2) != dxl::kXl330M288) { ended_ = "wrong_servo"; return; }
      found = id_;
      found_baud = baud_;
      heard_ = 0;
      silent();  // and on to the next
      return;
    case Step::Alone:
      if (++tries_ == kAlone) next(Step::TorqueOff);
      return;
    case Step::TorqueOff: step_ = Step::IsLimp; return;
    case Step::IsLimp:
      if (a.error == 0 && a.n == 1 && a.data[0] == 0) after_limp();
      else again(Step::TorqueOff, "wont_go_limp");
      return;
    case Step::FindId:
    case Step::FindSpeed: after_limp(); return;
    case Step::SetId:
    case Step::SetSpeed: waiting_ = true; return;  // wait it out all the same
  }
}

// No good answer in time.
void Number::silent() {
  switch (step_) {
    case Step::Scan:
      if (!quiet()) { ended_ = "garbled"; return; }
      if (++id_ <= kLastId) return;
      id_ = 0;
      if (baud_ == kFactoryBaud) { baud_ = kBaud; return; }
      if (found < 0) { ended_ = "none"; return; }
      id_ = found;
      baud_ = found_baud;
      next(Step::Alone);
      return;
    case Step::Alone: ended_ = "garbled"; return;
    case Step::TorqueOff:
    case Step::IsLimp: again(Step::TorqueOff, "wont_go_limp"); return;
    case Step::SetId: id_ = want_; step_ = Step::FindId; return;
    case Step::FindId: id_ = found; again(Step::SetId, "wont_change"); return;
    case Step::SetSpeed: baud_ = kBaud; step_ = Step::FindSpeed; return;
    case Step::FindSpeed: baud_ = kFactoryBaud; again(Step::SetSpeed, "wont_change"); return;
  }
}

}  // namespace head
