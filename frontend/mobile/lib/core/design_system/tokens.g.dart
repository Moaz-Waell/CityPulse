// GENERATED FILE — do not edit. Source: frontend/design-tokens/design-tokens.json
// ignore_for_file: constant_identifier_names, non_constant_identifier_names

import 'package:flutter/painting.dart';

abstract final class CpPalette {
  static const blue50 = Color(0xFFEEF4FB);
  static const blue100 = Color(0xFFD5E3F5);
  static const blue200 = Color(0xFFA9C6EA);
  static const blue300 = Color(0xFF74A2DB);
  static const blue400 = Color(0xFF4380C9);
  static const blue500 = Color(0xFF2563B0);
  static const blue600 = Color(0xFF1D4F94);
  static const blue700 = Color(0xFF183F76);
  static const blue800 = Color(0xFF132F58);
  static const blue900 = Color(0xFF0D1F3B);
  static const red50 = Color(0xFFFDF0EF);
  static const red100 = Color(0xFFFAD7D4);
  static const red300 = Color(0xFFF08C82);
  static const red500 = Color(0xFFD92D20);
  static const red600 = Color(0xFFB42318);
  static const red700 = Color(0xFF912018);
  static const red900 = Color(0xFF55160C);
  static const ink0 = Color(0xFFFFFFFF);
  static const ink25 = Color(0xFFF8F9FB);
  static const ink50 = Color(0xFFF1F3F6);
  static const ink100 = Color(0xFFE3E7ED);
  static const ink200 = Color(0xFFC9D0DA);
  static const ink300 = Color(0xFFA6B0BE);
  static const ink400 = Color(0xFF7D8899);
  static const ink500 = Color(0xFF5B6677);
  static const ink600 = Color(0xFF444E5E);
  static const ink700 = Color(0xFF313946);
  static const ink800 = Color(0xFF1F2530);
  static const ink900 = Color(0xFF12161D);
  static const ink950 = Color(0xFF0A0D12);
  static const green50 = Color(0xFFE8F5EE);
  static const green300 = Color(0xFF75D6A3);
  static const green600 = Color(0xFF1E7F4F);
  static const green700 = Color(0xFF186A42);
  static const green900 = Color(0xFF0F2E20);
  static const amber50 = Color(0xFFFEF4E6);
  static const amber300 = Color(0xFFFDB022);
  static const amber500 = Color(0xFFF79009);
  static const amber600 = Color(0xFFB54708);
  static const amber700 = Color(0xFF93370D);
  static const amber900 = Color(0xFF3A2108);
  static const orange50 = Color(0xFFFFF1E8);
  static const orange300 = Color(0xFFFDA27A);
  static const orange600 = Color(0xFFC2410C);
  static const orange700 = Color(0xFFB93815);
  static const orange900 = Color(0xFF3D1608);
  static const indigo50 = Color(0xFFEEF0FB);
  static const indigo600 = Color(0xFF3949AB);
  static const indigo700 = Color(0xFF3437A0);
  static const teal50 = Color(0xFFE6F6F8);
  static const teal600 = Color(0xFF0E7C86);
  static const teal700 = Color(0xFF0B6474);
  static const violet50 = Color(0xFFF4EBFF);
  static const violet700 = Color(0xFF6927DA);
}

abstract final class CpSemanticLight {
  static const bg = Color(0xFFF8F9FB);
  static const surface = Color(0xFFFFFFFF);
  static const surfaceRaised = Color(0xFFFFFFFF);
  static const surfaceSunken = Color(0xFFF1F3F6);
  static const border = Color(0xFFE3E7ED);
  static const borderStrong = Color(0xFFC9D0DA);
  static const text = Color(0xFF12161D);
  static const textMuted = Color(0xFF5B6677);
  static const textInverse = Color(0xFFFFFFFF);
  static const primary = Color(0xFF1D4F94);
  static const primaryHover = Color(0xFF183F76);
  static const onPrimary = Color(0xFFFFFFFF);
  static const primarySubtle = Color(0xFFEEF4FB);
  static const emergency = Color(0xFFB42318);
  static const emergencyHover = Color(0xFF912018);
  static const onEmergency = Color(0xFFFFFFFF);
  static const emergencySubtle = Color(0xFFFDF0EF);
  static const danger = Color(0xFFB42318);
  static const success = Color(0xFF1E7F4F);
  static const warning = Color(0xFFB54708);
  static const info = Color(0xFF1D4F94);
  static const focusRing = Color(0xFF4380C9);
}

abstract final class CpSemanticDark {
  static const bg = Color(0xFF0B0F15);
  static const surface = Color(0xFF121822);
  static const surfaceRaised = Color(0xFF18202C);
  static const surfaceSunken = Color(0xFF0A0D12);
  static const border = Color(0xFF263041);
  static const borderStrong = Color(0xFF3A4658);
  static const text = Color(0xFFE6EAF0);
  static const textMuted = Color(0xFF9AA5B5);
  static const textInverse = Color(0xFF0A0D12);
  static const primary = Color(0xFF74A2DB);
  static const primaryHover = Color(0xFFA9C6EA);
  static const onPrimary = Color(0xFF0A0D12);
  static const primarySubtle = Color(0xFF132F58);
  static const emergency = Color(0xFFD92D20);
  static const emergencyHover = Color(0xFFB42318);
  static const onEmergency = Color(0xFFFFFFFF);
  static const emergencySubtle = Color(0xFF55160C);
  static const danger = Color(0xFFF08C82);
  static const success = Color(0xFF75D6A3);
  static const warning = Color(0xFFFDB022);
  static const info = Color(0xFF74A2DB);
  static const focusRing = Color(0xFF74A2DB);
}

/// Status colours: (foreground, background) per mode.
class CpStatusPair {
  const CpStatusPair(this.fg, this.bg);
  final Color fg;
  final Color bg;
}

abstract final class CpStatusTicket {
  static const submittedLight = CpStatusPair(Color(0xFF313946), Color(0xFFE3E7ED));
  static const submittedDark = CpStatusPair(Color(0xFFC9D0DA), Color(0xFF263041));
  static const submittedLabel = 'Submitted';
  static const submittedIcon = 'paper-plane-tilt';
  static const triagedLight = CpStatusPair(Color(0xFF183F76), Color(0xFFEEF4FB));
  static const triagedDark = CpStatusPair(Color(0xFFA9C6EA), Color(0xFF132F58));
  static const triagedLabel = 'Triaged';
  static const triagedIcon = 'funnel';
  static const assignedLight = CpStatusPair(Color(0xFF3437A0), Color(0xFFEEF0FB));
  static const assignedDark = CpStatusPair(Color(0xFFC3C8F5), Color(0xFF1E2150));
  static const assignedLabel = 'Assigned';
  static const assignedIcon = 'user-check';
  static const enRouteLight = CpStatusPair(Color(0xFF0B6474), Color(0xFFE6F6F8));
  static const enRouteDark = CpStatusPair(Color(0xFF8EE0E8), Color(0xFF0A2E33));
  static const enRouteLabel = 'Crew en route';
  static const enRouteIcon = 'truck';
  static const inProgressLight = CpStatusPair(Color(0xFF93370D), Color(0xFFFEF4E6));
  static const inProgressDark = CpStatusPair(Color(0xFFFDB022), Color(0xFF3A2108));
  static const inProgressLabel = 'In progress';
  static const inProgressIcon = 'wrench';
  static const resolvedLight = CpStatusPair(Color(0xFF186A42), Color(0xFFE8F5EE));
  static const resolvedDark = CpStatusPair(Color(0xFF75D6A3), Color(0xFF0F2E20));
  static const resolvedLabel = 'Fixed – confirm?';
  static const resolvedIcon = 'check-circle';
  static const closedVerifiedLight = CpStatusPair(Color(0xFFFFFFFF), Color(0xFF1E7F4F));
  static const closedVerifiedDark = CpStatusPair(Color(0xFF0A0D12), Color(0xFF75D6A3));
  static const closedVerifiedLabel = 'Closed · verified';
  static const closedVerifiedIcon = 'seal-check';
  static const closedAutoLight = CpStatusPair(Color(0xFF444E5E), Color(0xFFE3E7ED));
  static const closedAutoDark = CpStatusPair(Color(0xFF9AA5B5), Color(0xFF1F2530));
  static const closedAutoLabel = 'Closed · auto';
  static const closedAutoIcon = 'clock';
  static const closedByManagerLight = CpStatusPair(Color(0xFF1F2530), Color(0xFFC9D0DA));
  static const closedByManagerDark = CpStatusPair(Color(0xFFE6EAF0), Color(0xFF3A4658));
  static const closedByManagerLabel = 'Closed by manager';
  static const closedByManagerIcon = 'gavel';
  static const disputedEscalatedLight = CpStatusPair(Color(0xFFB93815), Color(0xFFFFF1E8));
  static const disputedEscalatedDark = CpStatusPair(Color(0xFFFDA27A), Color(0xFF3D1608));
  static const disputedEscalatedLabel = 'Disputed';
  static const disputedEscalatedIcon = 'warning-diamond';
  static const reopenedLight = CpStatusPair(Color(0xFF6927DA), Color(0xFFF4EBFF));
  static const reopenedDark = CpStatusPair(Color(0xFFD6BBFB), Color(0xFF2A1550));
  static const reopenedLabel = 'Reopened';
  static const reopenedIcon = 'arrow-counter-clockwise';
  static const rejectedLight = CpStatusPair(Color(0xFF5B6677), Color(0xFFF1F3F6));
  static const rejectedDark = CpStatusPair(Color(0xFF9AA5B5), Color(0xFF1F2530));
  static const rejectedLabel = 'Rejected';
  static const rejectedIcon = 'x-circle';
}

abstract final class CpStatusEmergency {
  static const receivedLight = CpStatusPair(Color(0xFFFFFFFF), Color(0xFFB42318));
  static const receivedDark = CpStatusPair(Color(0xFFFFFFFF), Color(0xFFB42318));
  static const receivedLabel = 'New alert';
  static const receivedIcon = 'siren';
  static const acknowledgedLight = CpStatusPair(Color(0xFF912018), Color(0xFFFAD7D4));
  static const acknowledgedDark = CpStatusPair(Color(0xFFF08C82), Color(0xFF55160C));
  static const acknowledgedLabel = 'Acknowledged';
  static const acknowledgedIcon = 'eye';
  static const dispatchedLight = CpStatusPair(Color(0xFF3437A0), Color(0xFFEEF0FB));
  static const dispatchedDark = CpStatusPair(Color(0xFFC3C8F5), Color(0xFF1E2150));
  static const dispatchedLabel = 'Unit dispatched';
  static const dispatchedIcon = 'navigation-arrow';
  static const onSceneLight = CpStatusPair(Color(0xFF0B6474), Color(0xFFE6F6F8));
  static const onSceneDark = CpStatusPair(Color(0xFF8EE0E8), Color(0xFF0A2E33));
  static const onSceneLabel = 'On scene';
  static const onSceneIcon = 'map-pin';
  static const closedLight = CpStatusPair(Color(0xFF444E5E), Color(0xFFE3E7ED));
  static const closedDark = CpStatusPair(Color(0xFF9AA5B5), Color(0xFF1F2530));
  static const closedLabel = 'Closed';
  static const closedIcon = 'check';
  static const cancelledLight = CpStatusPair(Color(0xFF444E5E), Color(0xFFE3E7ED));
  static const cancelledDark = CpStatusPair(Color(0xFF9AA5B5), Color(0xFF1F2530));
  static const cancelledLabel = 'Cancelled';
  static const cancelledIcon = 'prohibit';
  static const falseAlarmLight = CpStatusPair(Color(0xFF444E5E), Color(0xFFE3E7ED));
  static const falseAlarmDark = CpStatusPair(Color(0xFF9AA5B5), Color(0xFF1F2530));
  static const falseAlarmLabel = 'False alarm';
  static const falseAlarmIcon = 'bell-slash';
}

abstract final class CpStatusPriority {
  static const p1Light = CpStatusPair(Color(0xFFFFFFFF), Color(0xFFB42318));
  static const p1Dark = CpStatusPair(Color(0xFFFFFFFF), Color(0xFFB42318));
  static const p1Label = 'P1';
  static const p2Light = CpStatusPair(Color(0xFF93370D), Color(0xFFFEF4E6));
  static const p2Dark = CpStatusPair(Color(0xFFFDB022), Color(0xFF3A2108));
  static const p2Label = 'P2';
  static const p3Light = CpStatusPair(Color(0xFF313946), Color(0xFFE3E7ED));
  static const p3Dark = CpStatusPair(Color(0xFFC9D0DA), Color(0xFF263041));
  static const p3Label = 'P3';
}

abstract final class CpStatusReceipt {
  static const queuedLight = CpStatusPair(Color(0xFF5B6677), Color(0xFFF1F3F6));
  static const queuedDark = CpStatusPair(Color(0xFF9AA5B5), Color(0xFF1F2530));
  static const queuedLabel = 'Sending…';
  static const queuedIcon = 'hourglass-medium';
  static const acceptedLight = CpStatusPair(Color(0xFF186A42), Color(0xFFE8F5EE));
  static const acceptedDark = CpStatusPair(Color(0xFF75D6A3), Color(0xFF0F2E20));
  static const acceptedLabel = 'Received';
  static const acceptedIcon = 'check-circle';
  static const mergedLight = CpStatusPair(Color(0xFF183F76), Color(0xFFEEF4FB));
  static const mergedDark = CpStatusPair(Color(0xFFA9C6EA), Color(0xFF132F58));
  static const mergedLabel = 'Added as upvote';
  static const mergedIcon = 'arrow-fat-up';
  static const failedLight = CpStatusPair(Color(0xFFB42318), Color(0xFFFDF0EF));
  static const failedDark = CpStatusPair(Color(0xFFF08C82), Color(0xFF55160C));
  static const failedLabel = 'Not sent';
  static const failedIcon = 'warning-circle';
}

abstract final class CpBranch {
  static const police = Color(0xFF3949AB);
  static const policeLabel = 'Police';
  static const ambulance = Color(0xFF0E7C86);
  static const ambulanceLabel = 'Ambulance';
  static const fire = Color(0xFFC2410C);
  static const fireLabel = 'Firefighters';
  static const unclassified = Color(0xFFB42318);
  static const unclassifiedLabel = 'Unclassified';
}

abstract final class CpSpace {
  static const double s0 = 0.0;
  static const double s0_5 = 2.0;
  static const double s1 = 4.0;
  static const double s2 = 8.0;
  static const double s3 = 12.0;
  static const double s4 = 16.0;
  static const double s5 = 20.0;
  static const double s6 = 24.0;
  static const double s8 = 32.0;
  static const double s10 = 40.0;
  static const double s12 = 48.0;
  static const double s16 = 64.0;
  static const double s20 = 80.0;
}

abstract final class CpRadius {
  static const double xs = 4.0;
  static const double sm = 6.0;
  static const double md = 10.0;
  static const double lg = 16.0;
  static const double full = 999.0;
}

abstract final class CpFont {
  static const sans = 'IBM Plex Sans';
  static const sansArabic = 'IBM Plex Sans Arabic';
  static const mono = 'IBM Plex Mono';
}

class CpTypeSpec {
  const CpTypeSpec(this.size, this.line, this.weight, this.tracking);
  final double size;
  final double line;
  final int weight;
  final double tracking;
}

abstract final class CpType {
  static const display = CpTypeSpec(32.0, 40.0, 600, -0.4);
  static const h1 = CpTypeSpec(24.0, 32.0, 600, -0.2);
  static const h2 = CpTypeSpec(20.0, 28.0, 600, -0.1);
  static const h3 = CpTypeSpec(17.0, 24.0, 600, 0.0);
  static const bodyLg = CpTypeSpec(16.0, 24.0, 400, 0.0);
  static const body = CpTypeSpec(14.0, 20.0, 400, 0.0);
  static const label = CpTypeSpec(13.0, 16.0, 500, 0.1);
  static const caption = CpTypeSpec(12.0, 16.0, 400, 0.1);
  static const mono = CpTypeSpec(13.0, 20.0, 400, 0.0);
  static const double arabicLineHeightExtra = 4.0;
}

abstract final class CpMotion {
  static const fast = Duration(milliseconds: 120);
  static const base = Duration(milliseconds: 200);
  static const slow = Duration(milliseconds: 320);
  static const pulse = Duration(milliseconds: 1200);
  static const holdToSend = Duration(milliseconds: 1000);
}

abstract final class CpSize {
  static const double touchTargetMobile = 48.0;
  static const double controlWebDense = 32.0;
  static const double controlWebDefault = 40.0;
  static const double sosBarHeight = 64.0;
  static const double panicButtonDiameter = 168.0;
  static const double iconSm = 16.0;
  static const double iconMd = 20.0;
  static const double iconLg = 24.0;
}

abstract final class CpDataviz {
  static const roads = Color(0xFF2563B0);
  static const lighting = Color(0xFFF79009);
  static const water = Color(0xFF0E7C86);
  static const waste = Color(0xFF6927DA);
  static const parks = Color(0xFF1E7F4F);
  static const heatRamp = [Color(0xFFFEF4E6), Color(0xFFFDB022), Color(0xFFF79009), Color(0xFFB54708), Color(0xFF7A2E0E)];
  static const ratingStar = Color(0xFFF79009);
}
