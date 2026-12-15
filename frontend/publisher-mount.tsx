import { useRef } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import CitedAnswerChatInput, { type CitedAnswerChatInputProps, type CitedSource } from './publisher/Component';
import AIToolCalls, { type ToolCallItem } from './publisher/ai-tool-calls';

export type { CitedSentence, CitedSource } from './publisher/Component';
export type { ToolCallItem } from './publisher/ai-tool-calls';

type Props = Omit<CitedAnswerChatInputProps, 'onSourceClick'> & {
  onEvidence?: (source: CitedSource, origin: HTMLButtonElement | null) => void;
  calls?: ToolCallItem[];
};

function PublisherView({onEvidence, calls, ...props}: Props) {
  const clicked = useRef<HTMLButtonElement | null>(null);
  return (
    <>
      <div className="ask-publisher-stage" onClickCapture={event => {
        clicked.current = event.target instanceof Element ? event.target.closest('button') : null;
      }}>
        <CitedAnswerChatInput {...props} onSourceClick={source => onEvidence?.(source, clicked.current)} />
      </div>
      {calls?.length ? <div className="ask-publisher-tools" aria-label="Verified tool activity"><AIToolCalls calls={calls} /></div> : null}
    </>
  );
}

export function mountPublisher(element: HTMLElement) {
  const root = createRoot(element);
  return {
    render(props: Props) {
      const phase = props.status === 'reading' ? 'pending' : 'settled';
      flushSync(() => root.render(<PublisherView key={phase} {...props} />));
    },
    unmount() { root.unmount(); },
  };
}
