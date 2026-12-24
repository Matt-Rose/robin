#include "board.hpp"

namespace head {

// `kept` is 0, or 1 more than how long the updating light has been running.
Board::Board(uint32_t kept, const FaceCfg& cfg)
    : cfg_(cfg), face_(cfg), updating_(kept > 0), updating_ms_(kept ? kept - 1 : 0) {}

Show Board::show() const {
  if (updating_) return updating_ms_ < cfg_.updating_most ? Show::Updating : Show::OwnFace;
  return pi_heard() ? Show::Picture : Show::OwnFace;
}

void Board::tick(uint32_t now, const uint8_t* pi, size_t pi_n, BoardOut& out) {
  if (updating_ && started_ && updating_ms_ < cfg_.updating_most) updating_ms_ += now - now_;
  now_ = now;

  for (size_t i = 0; i < pi_n; i++) {
    if (!reader_.push(pi[i], cmd_)) continue;
    const bool was_away = !pi_heard();
    heard_ = true;
    heard_at_ = now;
    const bool wanted = cmd_.show == Show::Updating;
    // A Pi that comes back and asks again has a new update. One that keeps asking has the same one.
    if (wanted != updating_ || was_away) updating_ms_ = 0;
    updating_ = wanted;
  }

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
    status_.seq++;
    status_.uptime = now;
    status_.state = pi_heard() ? 1 : 0;
    status_.rejected = reader_.rejected;
    out.pi_n = encode_status(status_, out.pi);
  }
  out.kept = updating_ ? updating_ms_ + 1 : 0;
  started_ = true;
}

}  // namespace head
