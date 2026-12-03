import 'package:flutter/material.dart';

/// The RegForge brand mark (rendered from logo-transparent.svg by
/// scripts/generate_brand_assets.py). Transparent background, so it sits on
/// any surface without a tile behind it.
class RegForgeLogo extends StatelessWidget {
  final double size;

  const RegForgeLogo({super.key, this.size = 48});

  @override
  Widget build(BuildContext context) {
    return Image.asset(
      'assets/images/logo.png',
      width: size,
      height: size,
      fit: BoxFit.contain,
      filterQuality: FilterQuality.high,
      semanticLabel: 'RegForge',
    );
  }
}
