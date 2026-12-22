import g2p_en
import nltk


class PhoneticParser:
    def __init__(self):
        self.g2p = g2p_en.G2p()
        self.download_resources()

    def download_resources(self):
        # g2p_en checks for 'averaged_perceptron_tagger' (without _eng suffix)
        nltk.download('averaged_perceptron_tagger')
        nltk.download('cmudict')

    def parse(self, input_str):
        return self.g2p(input_str)

    def get_phonemes(self):
        return self.g2p.phonemes
