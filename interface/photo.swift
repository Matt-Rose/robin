// Makes upright JPEGs with nothing in them but the picture: no place, date or camera.
// For src/robin/interface/trials/from_photos.py, which compiles it.
//
// A line in:  where to \t longest side \t its shape (width / height, or 0) \t a file \t another ...
// A line out: where to \t width \t height, of the biggest file with that shape. Or "" and 0s.
import CoreGraphics
import Foundation
import ImageIO

setvbuf(stdout, nil, _IOLBF, 0)

func size(_ source: CGImageSource) -> (Double, Double)? {
  guard let all = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
    let w = all[kCGImagePropertyPixelWidth] as? Double,
    let h = all[kCGImagePropertyPixelHeight] as? Double
  else { return nil }
  let turned = (all[kCGImagePropertyOrientation] as? Int ?? 1) >= 5
  return turned ? (h, w) : (w, h)
}

func make(_ to: String, _ longest: Int, _ shape: Double, _ files: [String]) -> (Int, Int)? {
  var best: (CGImageSource, Double)?
  for file in files {
    let url = URL(fileURLWithPath: file) as CFURL
    guard let source = CGImageSourceCreateWithURL(url, nil), let (w, h) = size(source) else { continue }
    if shape > 0 && abs(w / h / shape - 1) > 0.02 { continue }
    if best == nil || max(w, h) > best!.1 { best = (source, max(w, h)) }
  }
  guard let (source, side) = best else { return nil }
  let how: [CFString: Any] = [
    kCGImageSourceCreateThumbnailFromImageAlways: true,
    kCGImageSourceCreateThumbnailWithTransform: true,
    kCGImageSourceThumbnailMaxPixelSize: min(longest, Int(side)),
  ]
  guard let small = CGImageSourceCreateThumbnailAtIndex(source, 0, how as CFDictionary),
    let page = CGContext(
      data: nil, width: small.width, height: small.height, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
  else { return nil }
  page.draw(small, in: CGRect(x: 0, y: 0, width: small.width, height: small.height))
  let url = URL(fileURLWithPath: to) as CFURL
  guard let picture = page.makeImage(),
    let file = CGImageDestinationCreateWithURL(url, "public.jpeg" as CFString, 1, nil)
  else { return nil }
  CGImageDestinationAddImage(file, picture, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
  return CGImageDestinationFinalize(file) ? (small.width, small.height) : nil
}

while let line = readLine() {
  autoreleasepool {
    let x = line.components(separatedBy: "\t")
    let made = make(x[0], Int(x[1])!, Double(x[2])!, Array(x[3...]))
    print("\(made == nil ? "" : x[0])\t\(made?.0 ?? 0)\t\(made?.1 ?? 0)")
  }
}
