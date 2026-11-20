import React from 'react';

/**
 * A name that may break after each underscore (`<wbr>`): a cluster id or a scaffold wraps at the joints of its parts, not in the middle of one, so a table that is too narrow for the whole id gives
 * it two lines and the longest part is the id's least width (`overflow-wrap: anywhere` would let the table squeeze the column to one letter). The text, as read, is the name unchanged (T806).
 */
export const Breakable: React.FC<{ text: string }> = ({ text }) => {
  const parts = text.split(/(?<=_)/);
  return (
    <>
      {parts.map((part, index) => (
        <React.Fragment key={index}>
          {part}
          {index < parts.length - 1 && <wbr />}
        </React.Fragment>
      ))}
    </>
  );
};
