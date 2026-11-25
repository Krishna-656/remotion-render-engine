import {loadFont as loadMontserratFont} from '@remotion/google-fonts/Montserrat';
import {loadFont as loadJetBrainsMonoFont} from '@remotion/google-fonts/JetBrainsMono';
import {loadFont as loadNotoSansTeluguFont} from '@remotion/google-fonts/NotoSansTelugu';

export const montserratFont = loadMontserratFont('normal', {
  weights: ['700', '800', '900'],
});

export const jetbrainsMonoFont = loadJetBrainsMonoFont();

export const notoSansTeluguFont = loadNotoSansTeluguFont();

export const FONTS = {
  montserrat: montserratFont.fontFamily,
  jetbrainsMono: jetbrainsMonoFont.fontFamily,
  notoSansTelugu: notoSansTeluguFont.fontFamily,
  heading: `${montserratFont.fontFamily}, -apple-system, sans-serif`,
  code: `${jetbrainsMonoFont.fontFamily}, "Consolas", monospace`,
  telugu: `${notoSansTeluguFont.fontFamily}, sans-serif`,
};
