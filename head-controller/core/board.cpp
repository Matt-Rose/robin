#include "board.hpp"

namespace head {

// `kept.updating` is 0, or 1 more than how long the updating light has been running.
Board::Board(const Kept& kept, const FaceCfg& cfg, const HeadCfg& head)
    : cfg_(cfg), face_(cfg), neck_(kept.neck, head), brows_(head), updating_(kept.updating > 0),
      updating_ms_(kept.updating ? kept.updating - 1 : 0) {}

Show Board::show() const {
  if (updating_) return updating_ms_ < cfg_.updating_most ? Show::Updating : Show::OwnFace;
  return pi_heard() ? Show::Picture : Show::OwnFace;
}

Wish Board::wish() const {
  Wish w;
  w.heard = pi_heard();
  w.hold = cmd_.hold;
  w.rest = cmd_.rest;
  w.ack = cmd_.ack;
  for (int j = 0; j < kJoints; j++) {
    w.angle[j] = static_cast<float>(cmd_.angle[j]) / 100;
    w.speed[j] = static_cast<float>(cmd_.speed[j]) / 100;
  }
  return w;
}

void Board::report(uint32_t now) {
  Status& s = status_;
  s.seq++;
  s.uptime = now;
  s.state = !pi_heard() ? 0 : neck_.resting() ? 2 : 1;
  s.event = neck_.event();
  s.causes = neck_.causes();
  for (int j = 0; j < kJoints; j++) {
    s.joint[j] = static_cast<uint8_t>(neck_.state(j));
    s.angle[j] = static_cast<int16_t>(neck_.angle(j) * 100);
    s.current[j] = static_cast<int16_t>(neck_.current(j));
    s.temperature[j] = static_cast<uint8_t>(neck_.temperature(j));
    s.disturbed[j] = neck_.disturbed(j);
  }
  s.clipped = neck_.clipped();
  s.rejected = reader_.rejected;
  s.bus_errors = static_cast<uint16_t>(neck_.bus_errors());
}

void Board::tick(uint32_t now, const BoardIn& in, BoardOut& out) {
  if (updating_ && started_ && updating_ms_ < cfg_.updating_most) updating_ms_ += now - now_;
  now_ = now;

  for (size_t i = 0; i < in.pi_n; i++) {
    if (!reader_.push(in.pi[i], cmd_)) continue;
    const bool was_away = !pi_heard(), called = cmd_.signs & kEars && !ears_;
    ears_ = cmd_.signs & kEars;
    if (called) brows_.place_again();
    heard_ = true;
    heard_at_ = now;
    const bool wanted = cmd_.show == Show::Updating;
    // A Pi that comes back and asks again has a new update. One that keeps asking has the same one.
    if (wanted != updating_ || was_away) updating_ms_ = 0;
    updating_ = wanted;
  }

  neck_.tick(now, wish(), brows_.both_moving(), in.servos, in.servos_n, out.servos);
  brows_.tick(now, heard_ ? cmd_.brow : nullptr, neck_.moving());
  out.brow_us[0] = brows_.pulse_us[0];
  out.brow_us[1] = brows_.pulse_us[1];

  out.draw = !started_ || now - drew_at_ >= cfg_.draw_every;
  if (out.draw) {
    drew_at_ = now;
    status_.showing = show();
    face_.draw(now, status_.showing, cmd_, updating_ms_, out.lights);
    status_.signs = face_.signs;
    status_.dimmed = face_.dimmed;
    status_.last_command = cmd_.seq;
  }

  out.pi_n = 0;
  if (!started_ || now - said_at_ >= cfg_.status_every) {
    said_at_ = now;
    status_.supply = in.supply_mv;
    report(now);
    out.pi_n = encode_status(status_, out.pi);
  }
  out.kept = {updating_ ? updating_ms_ + 1 : 0, neck_.kept()};
  started_ = true;
}

}  // namespace head
