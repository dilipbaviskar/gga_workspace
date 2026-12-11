import io

import torch
from PIL import Image


class OSAtlasBackend:
    def __init__(self, model, processor, max_new_tokens=48):
        self.model = model
        self.processor = processor
        self.max_new_tokens = max_new_tokens
        self.last_generated_tokens = None

    def generate(self, jpeg, brief, reason, recent):
        image = Image.open(io.BytesIO(jpeg)).convert('RGB')
        task = (
            f'{brief}\nReason: {reason}\nRecent actions: {recent or ["none"]}\n'
            'Choose the next GUI action. If clicking a visible control, return '
            'CLICK <point>[[x,y]]</point> with x and y normalized from 0 to 1000. '
            'Otherwise return WAIT. Output one action only, without explanation.'
        )
        messages = [{
            'role': 'user',
            'content': [
                {'type': 'image', 'image': image},
                {'type': 'text', 'text': task},
            ],
        }]
        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.processor(
            text=[text], images=[image], padding=True, return_tensors='pt'
        ).to(self.model.device)
        with torch.inference_mode():
            generated = self.model.generate(
                **inputs, max_new_tokens=self.max_new_tokens, do_sample=False
            )
        generated = generated[:, inputs.input_ids.shape[1]:]
        self.last_generated_tokens = int(generated.shape[1])
        return self.processor.batch_decode(
            generated, skip_special_tokens=False, clean_up_tokenization_spaces=False
        )[0]


p3_planner_backend = None
if planner_model is not None and planner_processor is not None:
    p3_planner_backend = OSAtlasBackend(planner_model, planner_processor)
