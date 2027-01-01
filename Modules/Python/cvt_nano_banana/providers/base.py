"""What the rest of the code needs from an image service. Each service is a Provider in its own module,
listed in registry.py. Nothing outside providers/ knows what a service's requests look like."""

from ..prompts import edit_prompt


class ImageRequest(object):
    """One image to make. Pictures are (bytes, mime)."""

    def __init__(self, model, kind, prompt, frame=None, masks=(), references=(), size=None, aspect=None,
                 pixels=None):
        self.model = model
        self.kind = kind                  # "new", "edit", "inpaint", "outpaint" or "layers"
        self.prompt = prompt              # with any wording that goes with it
        self.frame = frame                # the picture to edit, or None for a new image
        self.masks = list(masks)          # white where the picture may change; several only for Layers
        self.references = list(references)
        self.size = size                  # as Provider.request_size gave it, or None
        self.aspect = aspect              # such as "16:9", or None
        self.pixels = pixels              # (width, height) of the frame, or of the comp for a new image

    def pictures(self):
        """Every picture, in the order the prompt's notes number them."""
        return ([self.frame] if self.frame else []) + self.masks + self.references

    def total_bytes(self):
        return sum(len(data) for data, _ in self.pictures())


class ImageResult(object):
    """What came back for one request: images, or one of the two reasons why there are none."""

    def __init__(self, images=(), note="", error="", no_image=""):
        self.images = list(images)  # [(bytes, mime)]
        self.note = note            # what the service said along with it
        self.error = error          # the request failed ("cancelled" when it was stopped)
        self.no_image = no_image    # the request went well, but the reply has no image


class Provider(object):
    name = ""            # as shown in messages
    models = []          # [(label, model ID)]; an ID belongs to one provider
    layers_model = None  # the model that can do Mode Layers, or None
    needs_key = True
    max_bytes = None     # the most one request's pictures may add up to, or None

    def key(self, typed=""):
        """The key to send, or "" when there is none."""
        return ""

    def problem(self):
        """Why nothing can be made now, or "". Asked before anything is rendered, so it must be quick."""
        return ""

    def tags(self, model):
        """(tag at the start of file names, Loader tag); never with a dot or a dash."""
        raise NotImplementedError

    def sizes(self, model):
        return ["Default"]

    def size_label(self, model, size):
        return size

    def prompt(self, typed, kind, wording, masked=False, references=0):
        """The typed prompt with this service's wording added (see prompts.edit_prompt)."""
        return edit_prompt(typed, kind, wording, masked, references)

    def request_size(self, size, sent):
        """(ImageRequest.size for a chosen size, True when the aspect must be left out)."""
        return None, False

    def size_note(self, size, sent):
        """A note for the status when the size asked for is not the size sent, or ""."""
        return ""

    def new_image_note(self, size, comp_size, returned):
        """A note for the status on a new image's size when it is not the comp's, or ""."""
        return ""

    def generate(self, key, request, tick=None):
        """Make one image: an ImageResult. It may run on a thread, so no Fusion calls in here. tick(), if
        given, is called often while waiting; when it returns False the request is to be stopped."""
        raise NotImplementedError

    def finished(self):
        """Called once after a job's last image, also when it failed or was cancelled. On the same thread."""
